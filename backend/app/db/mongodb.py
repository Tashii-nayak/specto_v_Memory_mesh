"""MongoDB Atlas / local MongoDB connection management using Motor."""

from __future__ import annotations

import logging
from typing import Optional

from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase
from pymongo import ASCENDING, DESCENDING

from app.core.config import get_settings

logger = logging.getLogger(__name__)


class MongoManager:
    """Manages the async Motor MongoDB client and database handle."""

    client: Optional[AsyncIOMotorClient] = None
    db: Optional[AsyncIOMotorDatabase] = None


mongo_manager = MongoManager()


async def connect_to_mongo() -> None:
    """Initialize MongoDB connection and ensure required indexes exist."""
    settings = get_settings()
    mongo_manager.client = AsyncIOMotorClient(
        settings.mongodb_uri,
        serverSelectionTimeoutMS=5000,
    )
    mongo_manager.db = mongo_manager.client[settings.mongodb_db_name]
    try:
        await mongo_manager.client.admin.command("ping")
        await ensure_indexes(mongo_manager.db)
        logger.info("Connected to MongoDB database '%s'", settings.mongodb_db_name)
    except Exception as exc:
        logger.warning("MongoDB ping failed during startup: %s", exc)


async def ensure_indexes(db: AsyncIOMotorDatabase) -> None:
    """Create indexes for memories, conflicts, timeline_events, and chat_messages."""
    await db.memories.create_index([("memory_id", ASCENDING)], unique=True)
    await db.memories.create_index([("workspace_id", ASCENDING), ("status", ASCENDING)])
    await db.memories.create_index([("workspace_id", ASCENDING), ("entity", ASCENDING), ("attribute", ASCENDING)])
    await db.memories.create_index([("recorded_at", DESCENDING)])

    await db.conflicts.create_index([("conflict_id", ASCENDING)], unique=True)
    await db.conflicts.create_index([("workspace_id", ASCENDING), ("resolution_status", ASCENDING)])

    await db.timeline_events.create_index([("event_id", ASCENDING)], unique=True)
    await db.timeline_events.create_index([("workspace_id", ASCENDING), ("timestamp", DESCENDING)])

    await db.chat_messages.create_index([("message_id", ASCENDING)], unique=True)
    await db.chat_messages.create_index([("workspace_id", ASCENDING), ("created_at", ASCENDING)])


async def close_mongo_connection() -> None:
    """Close MongoDB client cleanly on shutdown."""
    if mongo_manager.client is not None:
        mongo_manager.client.close()
        mongo_manager.client = None
        mongo_manager.db = None
        logger.info("Closed MongoDB connection")


async def get_database() -> AsyncIOMotorDatabase:
    """FastAPI dependency returning active database handle."""
    if mongo_manager.db is None:
        await connect_to_mongo()
    assert mongo_manager.db is not None
    return mongo_manager.db


async def check_mongo_health() -> dict:
    """Check live MongoDB connectivity."""
    if mongo_manager.client is None:
        return {"connected": False, "error": "MongoDB client not initialized"}
    try:
        await mongo_manager.client.admin.command("ping")
        return {"connected": True, "database": get_settings().mongodb_db_name}
    except Exception as exc:
        return {"connected": False, "error": str(exc)}
