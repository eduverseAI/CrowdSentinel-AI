from fastapi import APIRouter

router = APIRouter()


@router.get("/health", tags=["foundation"])
def read_health() -> dict[str, str]:
    return {"status": "ok"}
