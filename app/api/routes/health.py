from fastapi import APIRouter, status

router = APIRouter()

@router.get("/health", status_code=status.HTTP_200_OK, tags=["health"])
async def health_check():
    """Health check endpoint per CC-Assistant."""
    return {
        "status": "ok",
        "service": "CC-Assistant MVP",
        "version": "0.1.0",
        "timestamp": "2026-05-11"
    }
