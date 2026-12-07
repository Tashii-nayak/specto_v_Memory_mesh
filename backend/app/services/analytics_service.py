"""Real-time analytics and dashboard statistics computed from MongoDB collections."""

from __future__ import annotations

from collections import defaultdict
from typing import Dict

from motor.motor_asyncio import AsyncIOMotorDatabase

from app.models.memory import (
    ActivityPoint,
    AnalyticsResponse,
    DashboardStatsResponse,
    MemoryStatus,
    ResolutionStatus,
    SourceDistributionItem,
    StatementType,
    StatusBreakdownItem,
    TimelineEvent,
    TimelineEventType,
)


class AnalyticsService:
    """Computes live metrics and activity series from MongoDB."""

    async def get_dashboard_stats(
        self,
        db: AsyncIOMotorDatabase,
        workspace_id: str = "default",
    ) -> DashboardStatsResponse:
        mem_query = {"workspace_id": workspace_id}
        total = await db.memories.count_documents(mem_query)
        active = await db.memories.count_documents({**mem_query, "status": MemoryStatus.ACTIVE.value})
        historical = await db.memories.count_documents(
            {**mem_query, "status": MemoryStatus.HISTORICAL.value}
        )
        disputed = await db.memories.count_documents(
            {**mem_query, "status": MemoryStatus.DISPUTED.value}
        )
        inferred = await db.memories.count_documents(
            {**mem_query, "statement_type": StatementType.INFERRED.value}
        )

        cfl_query = {"workspace_id": workspace_id}
        conflicts_detected = await db.conflicts.count_documents(cfl_query)
        pending_conflicts = await db.conflicts.count_documents(
            {**cfl_query, "resolution_status": ResolutionStatus.PENDING.value}
        )
        resolved_conflicts = await db.conflicts.count_documents(
            {
                **cfl_query,
                "resolution_status": {
                    "$in": [
                        ResolutionStatus.APPROVED.value,
                        ResolutionStatus.REJECTED.value,
                        ResolutionStatus.AUTO_RESOLVED.value,
                    ]
                },
            }
        )

        memory_updates = await db.timeline_events.count_documents(
            {
                "workspace_id": workspace_id,
                "event_type": {
                    "$in": [
                        TimelineEventType.UPDATED.value,
                        TimelineEventType.SUPERSEDED.value,
                        TimelineEventType.CONFIRMED.value,
                    ]
                },
            }
        )

        recent_cursor = (
            db.timeline_events.find({"workspace_id": workspace_id}, {"_id": 0})
            .sort("timestamp", -1)
            .limit(12)
        )
        recent_docs = await recent_cursor.to_list(length=12)
        recent_events = [TimelineEvent.model_validate(d) for d in recent_docs]

        return DashboardStatsResponse(
            workspace_id=workspace_id,
            total_memories=total,
            active_memories=active,
            historical_memories=historical,
            disputed_memories=disputed,
            inferred_memories=inferred,
            conflicts_detected=conflicts_detected,
            pending_conflicts=pending_conflicts,
            resolved_conflicts=resolved_conflicts,
            memory_updates=memory_updates,
            recent_events=recent_events,
            is_demo=(workspace_id == "demo"),
        )

    async def get_analytics(
        self,
        db: AsyncIOMotorDatabase,
        workspace_id: str = "default",
    ) -> AnalyticsResponse:
        stats = await self.get_dashboard_stats(db, workspace_id=workspace_id)

        # Source distribution
        src_pipeline = [
            {"$match": {"workspace_id": workspace_id}},
            {"$group": {"_id": "$source_type", "count": {"$sum": 1}}},
            {"$sort": {"count": -1}},
        ]
        src_docs = await db.memories.aggregate(src_pipeline).to_list(length=50)
        source_distribution = [
            SourceDistributionItem(source_type=d["_id"] or "unknown", count=d["count"])
            for d in src_docs
        ]

        # Status breakdown
        status_breakdown = [
            StatusBreakdownItem(status="active", count=stats.active_memories),
            StatusBreakdownItem(status="historical", count=stats.historical_memories),
            StatusBreakdownItem(status="disputed", count=stats.disputed_memories),
        ]

        # Activity over time grouped by YYYY-MM-DD
        events_cursor = db.timeline_events.find(
            {"workspace_id": workspace_id},
            {"_id": 0, "event_type": 1, "timestamp": 1},
        ).sort("timestamp", 1)
        events = await events_cursor.to_list(length=2000)

        buckets: Dict[str, Dict[str, int]] = defaultdict(
            lambda: {"created": 0, "updated": 0, "conflicts": 0}
        )
        for evt in events:
            day = str(evt.get("timestamp", ""))[:10] or "unknown"
            etype = evt.get("event_type")
            if etype in {TimelineEventType.CREATED.value, TimelineEventType.COEXISTED.value}:
                buckets[day]["created"] += 1
            elif etype in {
                TimelineEventType.UPDATED.value,
                TimelineEventType.SUPERSEDED.value,
                TimelineEventType.CONFIRMED.value,
            }:
                buckets[day]["updated"] += 1
            elif etype in {
                TimelineEventType.CONFLICT_DETECTED.value,
                TimelineEventType.REJECTED.value,
            }:
                buckets[day]["conflicts"] += 1

        activity_over_time = [
            ActivityPoint(
                date=day,
                created=counts["created"],
                updated=counts["updated"],
                conflicts=counts["conflicts"],
            )
            for day, counts in sorted(buckets.items())
        ]

        # Decision counts from conflicts + timeline
        decision_pipeline = [
            {"$match": {"workspace_id": workspace_id}},
            {"$group": {"_id": "$decision", "count": {"$sum": 1}}},
        ]
        decision_docs = await db.conflicts.aggregate(decision_pipeline).to_list(length=20)
        decision_counts: Dict[str, int] = {d["_id"]: d["count"] for d in decision_docs if d.get("_id")}
        # Include ADD & COEXIST counts from timeline events for completeness
        decision_counts.setdefault("ADD", await db.timeline_events.count_documents(
            {"workspace_id": workspace_id, "event_type": TimelineEventType.CREATED.value}
        ))
        decision_counts.setdefault("COEXIST", await db.timeline_events.count_documents(
            {"workspace_id": workspace_id, "event_type": TimelineEventType.COEXISTED.value}
        ))

        return AnalyticsResponse(
            workspace_id=workspace_id,
            total_memories=stats.total_memories,
            active_memories=stats.active_memories,
            historical_memories=stats.historical_memories,
            disputed_memories=stats.disputed_memories,
            pending_conflicts=stats.pending_conflicts,
            resolved_conflicts=stats.resolved_conflicts,
            memory_updates=stats.memory_updates,
            source_distribution=source_distribution,
            status_breakdown=status_breakdown,
            activity_over_time=activity_over_time,
            decision_counts=decision_counts,
            is_demo=(workspace_id == "demo"),
        )


analytics_service = AnalyticsService()
