"""Dashboard, analytics, and demonstration workspace endpoints."""

from fastapi import APIRouter, Depends, Query
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.db.mongodb import get_database
from app.models.memory import AnalyticsResponse, DashboardStatsResponse
from app.services.analytics_service import analytics_service
from app.services.demo_service import demo_service

router = APIRouter(prefix="/api", tags=["Analytics & Demo"])


@router.get("/dashboard/stats", response_model=DashboardStatsResponse)
async def get_dashboard_stats(
    workspace_id: str = Query(default="default"),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    """Return real-time dashboard counts and recent timeline activity from MongoDB."""
    return await analytics_service.get_dashboard_stats(db, workspace_id=workspace_id)


@router.get("/analytics", response_model=AnalyticsResponse)
async def get_analytics(
    workspace_id: str = Query(default="default"),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    """Return comprehensive analytics series computed from MongoDB."""
    return await analytics_service.get_analytics(db, workspace_id=workspace_id)


@router.post("/demo/load")
async def load_demo_workspace(db: AsyncIOMotorDatabase = Depends(get_database)):
    """Run and load the reproducible Demonstration Mode workspace."""
    return await demo_service.load_reproducible_demo(db)


@router.delete("/demo/reset")
async def reset_demo_workspace(db: AsyncIOMotorDatabase = Depends(get_database)):
    """Clear all documents inside the Demo Workspace."""
    await demo_service.reset_demo_workspace(db)
    return {"workspace_id": "demo", "reset": True}
