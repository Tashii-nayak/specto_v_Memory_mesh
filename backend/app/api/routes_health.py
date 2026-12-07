"""Health check endpoint."""

from fastapi import APIRouter

from app.core.config import get_settings
from app.db.mongodb import check_mongo_health
from app.services.embedding_service import embedding_service
from app.services.gemini_client import gemini_client

router = APIRouter(tags=["Health"])


@router.get("/health")
async def health_check():
    """Return service health, MongoDB connectivity, and live AI module status."""
    settings = get_settings()
    mongo_status = await check_mongo_health()
    gemini_status = await gemini_client.verify_connection()
    return {
        "status": "ok" if mongo_status.get("connected") else "degraded",
        "app": settings.app_name,
        "environment": settings.app_env,
        "mongodb": mongo_status,
        "gemini_configured": settings.is_gemini_configured,
        "gemini_connected": gemini_status["connected"],
        "gemini_status": gemini_status["status"],
        "gemini_error": gemini_status.get("error"),
        "gemini_model": settings.gemini_model,
        "embedding_backend": embedding_service.backend_name,
    }
