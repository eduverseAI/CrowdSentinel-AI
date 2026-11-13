from datetime import datetime, timezone
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field, field_validator
from starlette.concurrency import run_in_threadpool

from app.api.dependencies import AuthenticatedPrincipal, require_authenticated_user
from app.api.supabase_rest import supabase_request

router = APIRouter(prefix="/communication", tags=["communication"])


class ConversationCreate(BaseModel):
    other_user_id: UUID


class MessageCreate(BaseModel):
    body: str = Field(min_length=1, max_length=4000)

    @field_validator("body")
    @classmethod
    def validate_body(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Message cannot be blank.")
        return normalized


class AnnouncementCreate(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    body: str = Field(min_length=1, max_length=2000)
    zone_id: str | None = Field(default=None, max_length=160)

    @field_validator("title", "body")
    @classmethod
    def trim_required_text(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("This field cannot be blank.")
        return normalized


class TaskCreate(BaseModel):
    volunteer_id: UUID
    title: str = Field(min_length=1, max_length=160)
    instructions: str = Field(min_length=1, max_length=2000)
    zone_id: str | None = Field(default=None, max_length=160)

    @field_validator("title", "instructions")
    @classmethod
    def trim_required_text(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("This field cannot be blank.")
        return normalized


class TaskStatusUpdate(BaseModel):
    status: Literal["Accepted", "Completed", "Cancelled"]


def _require_venue(principal: AuthenticatedPrincipal) -> str:
    if principal.role not in {"committee", "volunteer"}:
        raise HTTPException(status_code=403, detail="A trusted CrowdSentinel role is required.")
    if not principal.venue_id:
        raise HTTPException(
            status_code=403,
            detail=(
                "This account has no assigned venue in trusted app_metadata. "
                "Set app_metadata.venue_id before using communication."
            ),
        )
    return principal.venue_id


def _records(value: object) -> list[dict[str, object]]:
    if not isinstance(value, list):
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Supabase returned an invalid communication response.",
        )
    return [record for record in value if isinstance(record, dict)]


async def _db(
    path: str,
    *,
    method: str = "GET",
    params: dict[str, str | list[str]] | None = None,
    payload: object | None = None,
    prefer: str | None = None,
) -> object:
    return await run_in_threadpool(
        supabase_request,
        path,
        method=method,
        params=params,
        payload=payload,
        prefer=prefer,
    )


async def _venue_users(role: str, venue_id: str) -> list[dict[str, object]]:
    value = await _db(
        "rpc/list_crowdsentinel_users",
        method="POST",
        payload={"p_role": role, "p_venue_id": venue_id},
    )
    return _records(value)


async def _conversation_for_user(
    conversation_id: UUID,
    principal: AuthenticatedPrincipal,
    venue_id: str,
) -> dict[str, object]:
    rows = _records(
        await _db(
            "conversations",
            params={
                "select": "*",
                "id": f"eq.{conversation_id}",
                "venue_id": f"eq.{venue_id}",
                "limit": "1",
            },
        )
    )
    if not rows:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    conversation = rows[0]
    allowed = (
        conversation.get("volunteer_id") == principal.user_id
        if principal.role == "volunteer"
        else conversation.get("assigned_committee_id") in {None, principal.user_id}
    )
    if not allowed:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return conversation


@router.get("/users")
async def list_communication_users(
    principal: AuthenticatedPrincipal = Depends(require_authenticated_user),
) -> list[dict[str, object]]:
    venue_id = _require_venue(principal)
    role = "committee" if principal.role == "volunteer" else "volunteer"
    users = await _venue_users(role, venue_id)
    if principal.role == "volunteer" and principal.assigned_committee_id:
        users = [
            user
            for user in users
            if user.get("user_id") == principal.assigned_committee_id
        ]
    return users


@router.get("/conversations")
async def list_conversations(
    principal: AuthenticatedPrincipal = Depends(require_authenticated_user),
) -> list[dict[str, object]]:
    venue_id = _require_venue(principal)
    params = {
        "select": "*",
        "venue_id": f"eq.{venue_id}",
        "order": "updated_at.desc",
        "limit": "200",
    }
    if principal.role == "volunteer":
        params["volunteer_id"] = f"eq.{principal.user_id}"
    return _records(await _db("conversations", params=params))


@router.post("/conversations", status_code=status.HTTP_201_CREATED)
async def create_conversation(
    body: ConversationCreate,
    principal: AuthenticatedPrincipal = Depends(require_authenticated_user),
) -> dict[str, object]:
    venue_id = _require_venue(principal)
    other_role = "committee" if principal.role == "volunteer" else "volunteer"
    users = await _venue_users(other_role, venue_id)
    target_id = str(body.other_user_id)
    target = next((user for user in users if user.get("user_id") == target_id), None)
    if target is None:
        raise HTTPException(
            status_code=403,
            detail=f"The selected {other_role} account is not assigned to this venue.",
        )
    if (
        principal.role == "volunteer"
        and principal.assigned_committee_id
        and target_id != principal.assigned_committee_id
    ):
        raise HTTPException(status_code=403, detail="Message your assigned committee official.")

    volunteer_id = principal.user_id if principal.role == "volunteer" else target_id
    committee_id = target_id if principal.role == "volunteer" else principal.user_id
    existing = _records(
        await _db(
            "conversations",
            params={
                "select": "*",
                "venue_id": f"eq.{venue_id}",
                "volunteer_id": f"eq.{volunteer_id}",
                "assigned_committee_id": f"eq.{committee_id}",
                "limit": "1",
            },
        )
    )
    if existing:
        return existing[0]

    created = _records(
        await _db(
            "conversations",
            method="POST",
            payload={
                "venue_id": venue_id,
                "volunteer_id": volunteer_id,
                "assigned_committee_id": committee_id,
                "created_by": principal.user_id,
            },
            prefer="return=representation",
        )
    )
    if not created:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Supabase did not return the created conversation.",
        )
    return created[0]


@router.get("/conversations/{conversation_id}/messages")
async def list_messages(
    conversation_id: UUID,
    principal: AuthenticatedPrincipal = Depends(require_authenticated_user),
) -> list[dict[str, object]]:
    venue_id = _require_venue(principal)
    await _conversation_for_user(conversation_id, principal, venue_id)
    return _records(
        await _db(
            "messages",
            params={
                "select": "*",
                "conversation_id": f"eq.{conversation_id}",
                "order": "created_at.asc",
                "limit": "500",
            },
        )
    )


@router.post("/conversations/{conversation_id}/messages", status_code=status.HTTP_201_CREATED)
async def send_message(
    conversation_id: UUID,
    body: MessageCreate,
    principal: AuthenticatedPrincipal = Depends(require_authenticated_user),
) -> dict[str, object]:
    venue_id = _require_venue(principal)
    conversation = await _conversation_for_user(conversation_id, principal, venue_id)
    if principal.role == "volunteer":
        recipient_id = conversation.get("assigned_committee_id")
        if not recipient_id:
            raise HTTPException(
                status_code=409,
                detail="Select an assigned committee official before sending a message.",
            )
    else:
        recipient_id = conversation.get("volunteer_id")
    created = _records(
        await _db(
            "messages",
            method="POST",
            payload={
                "conversation_id": str(conversation_id),
                "sender_id": principal.user_id,
                "recipient_id": recipient_id,
                "body": body.body,
            },
            prefer="return=representation",
        )
    )
    if not created:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Supabase did not return the sent message.",
        )
    return created[0]


@router.post("/conversations/{conversation_id}/read")
async def mark_conversation_read(
    conversation_id: UUID,
    principal: AuthenticatedPrincipal = Depends(require_authenticated_user),
) -> dict[str, int]:
    venue_id = _require_venue(principal)
    await _conversation_for_user(conversation_id, principal, venue_id)
    read_at = datetime.now(timezone.utc).isoformat()
    updated = _records(
        await _db(
            "messages",
            method="PATCH",
            params={
                "conversation_id": f"eq.{conversation_id}",
                "recipient_id": f"eq.{principal.user_id}",
                "read_at": "is.null",
                "select": "id",
            },
            payload={"read_at": read_at},
            prefer="return=representation",
        )
    )
    notification_updates = _records(
        await _db(
            "notifications",
            method="PATCH",
            params={
                "recipient_id": f"eq.{principal.user_id}",
                "venue_id": f"eq.{venue_id}",
                "event_type": "eq.message",
                "payload->>conversation_id": f"eq.{conversation_id}",
                "read_at": "is.null",
                "select": "id",
            },
            payload={"read_at": read_at},
            prefer="return=representation",
        )
    )
    return {
        "read_messages": len(updated),
        "read_notifications": len(notification_updates),
    }


@router.get("/notifications")
async def list_notifications(
    unread_only: bool = False,
    principal: AuthenticatedPrincipal = Depends(require_authenticated_user),
) -> dict[str, object]:
    venue_id = _require_venue(principal)
    params = {
        "select": "*",
        "recipient_id": f"eq.{principal.user_id}",
        "venue_id": f"eq.{venue_id}",
        "order": "created_at.desc",
        "limit": "100",
    }
    if unread_only:
        params["read_at"] = "is.null"
    notifications = _records(await _db("notifications", params=params))
    unread_messages = _records(
        await _db(
            "messages",
            params={
                "select": "id",
                "recipient_id": f"eq.{principal.user_id}",
                "read_at": "is.null",
                "limit": "500",
            },
        )
    )
    return {
        "notifications": notifications,
        "unread_messages": len(unread_messages),
        "unread_notifications": sum(1 for item in notifications if item.get("read_at") is None),
    }


@router.post("/notifications/{notification_id}/read")
async def mark_notification_read(
    notification_id: UUID,
    principal: AuthenticatedPrincipal = Depends(require_authenticated_user),
) -> dict[str, object]:
    venue_id = _require_venue(principal)
    rows = _records(
        await _db(
            "notifications",
            method="PATCH",
            params={
                "id": f"eq.{notification_id}",
                "recipient_id": f"eq.{principal.user_id}",
                "venue_id": f"eq.{venue_id}",
                "read_at": "is.null",
                "select": "id,read_at",
            },
            payload={"read_at": datetime.now(timezone.utc).isoformat()},
            prefer="return=representation",
        )
    )
    if not rows:
        raise HTTPException(status_code=404, detail="Unread notification not found.")
    return rows[0]


@router.post("/announcements", status_code=status.HTTP_201_CREATED)
async def send_announcement(
    body: AnnouncementCreate,
    principal: AuthenticatedPrincipal = Depends(require_authenticated_user),
) -> dict[str, int]:
    venue_id = _require_venue(principal)
    if principal.role != "committee":
        raise HTTPException(status_code=403, detail="Only committee officials can send announcements.")
    volunteers = await _venue_users("volunteer", venue_id)
    if body.zone_id:
        status_rows = _records(
            await _db(
                "volunteer_status",
                params={
                    "select": "volunteer_id,zone_id",
                    "venue_id": f"eq.{venue_id}",
                    "limit": "1000",
                },
            )
        )
        zone_by_volunteer = {
            str(item.get("volunteer_id")): item.get("zone_id")
            for item in status_rows
        }
        volunteers = [
            volunteer
            for volunteer in volunteers
            if zone_by_volunteer.get(str(volunteer.get("user_id")), volunteer.get("zone_id"))
            == body.zone_id
        ]
    if not volunteers:
        raise HTTPException(
            status_code=422,
            detail="No volunteers are assigned to the selected venue or zone.",
        )
    notifications = [
        {
            "recipient_id": volunteer["user_id"],
            "venue_id": venue_id,
            "event_type": "announcement",
            "title": body.title,
            "payload": {
                "body": body.body,
                "zone_id": body.zone_id,
                "sent_by": principal.user_id,
            },
        }
        for volunteer in volunteers
    ]
    await _db("notifications", method="POST", payload=notifications, prefer="return=minimal")
    return {"delivered_to": len(notifications)}


@router.post("/tasks", status_code=status.HTTP_201_CREATED)
async def assign_task(
    body: TaskCreate,
    principal: AuthenticatedPrincipal = Depends(require_authenticated_user),
) -> dict[str, object]:
    venue_id = _require_venue(principal)
    if principal.role != "committee":
        raise HTTPException(status_code=403, detail="Only committee officials can assign tasks.")
    result = await _db(
        "rpc/assign_volunteer_task",
        method="POST",
        payload={
            "p_committee_id": principal.user_id,
            "p_volunteer_id": str(body.volunteer_id),
            "p_venue_id": venue_id,
            "p_zone_id": body.zone_id,
            "p_title": body.title,
            "p_instructions": body.instructions,
        },
    )
    if not isinstance(result, dict):
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Supabase did not return the task assignment.",
        )
    return result


@router.get("/tasks")
async def list_tasks(
    principal: AuthenticatedPrincipal = Depends(require_authenticated_user),
) -> list[dict[str, object]]:
    venue_id = _require_venue(principal)
    params = {
        "select": "*",
        "venue_id": f"eq.{venue_id}",
        "order": "created_at.desc",
        "limit": "500",
    }
    if principal.role == "volunteer":
        params["volunteer_id"] = f"eq.{principal.user_id}"
    return _records(await _db("task_assignments", params=params))


@router.post("/tasks/{task_id}/status")
async def update_task_status(
    task_id: UUID,
    body: TaskStatusUpdate,
    principal: AuthenticatedPrincipal = Depends(require_authenticated_user),
) -> dict[str, object]:
    venue_id = _require_venue(principal)
    if principal.role == "volunteer" and body.status == "Cancelled":
        raise HTTPException(status_code=403, detail="Volunteers cannot cancel task assignments.")
    result = await _db(
        "rpc/update_volunteer_task_status",
        method="POST",
        payload={
            "p_task_id": str(task_id),
            "p_user_id": principal.user_id,
            "p_venue_id": venue_id,
            "p_status": body.status,
        },
    )
    if not isinstance(result, dict):
        raise HTTPException(status_code=404, detail="Task assignment not found or not accessible.")
    return result
