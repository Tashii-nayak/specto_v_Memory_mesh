"""Pytest fixtures for MemoryMesh backend tests using real MongoDB."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest
import pytest_asyncio
from motor.motor_asyncio import AsyncIOMotorClient

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.db.mongodb import ensure_indexes  # noqa: E402


@pytest_asyncio.fixture
async def test_db():
    """Provide a clean isolated MongoDB database for each test."""
    uri = os.environ.get("TEST_MONGODB_URI", "mongodb://localhost:27018")
    client = AsyncIOMotorClient(uri, serverSelectionTimeoutMS=4000)
    db_name = "memorymesh_test"
    db = client[db_name]
    await client.admin.command("ping")
    for coll_name in ("memories", "conflicts", "timeline_events", "chat_messages"):
        await db[coll_name].delete_many({})
    await ensure_indexes(db)
    yield db
    for coll_name in ("memories", "conflicts", "timeline_events", "chat_messages"):
        await db[coll_name].delete_many({})
    client.close()
