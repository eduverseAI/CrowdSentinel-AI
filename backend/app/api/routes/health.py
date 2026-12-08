from fastapi import APIRouter, Response

router = APIRouter()


@router.get("/health", tags=["foundation"])
def read_health() -> dict[str, str]:
    return {"status": "ok"}


@router.head("/health", include_in_schema=False)
def head_health() -> Response:
    return Response(status_code=200)
