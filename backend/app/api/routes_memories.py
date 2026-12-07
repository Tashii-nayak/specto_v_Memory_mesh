"""Memory CRUD, extraction, conflict resolution, timeline, and graph endpoints."""

from __future__ import annotations

import re
import uuid
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.db.mongodb import get_database
from app.models.memory import (
    ConflictRecord,
    ExtractionRequest,
    ExtractionResponse,
    FactProcessResult,
    KnowledgeGraphResponse,
    MemoryRecord,
    ProcessMemoryRequest,
    ProcessMemoryResponse,
    ResolveConflictRequest,
    ResolveConflictResponse,
    TimelineEvent,
)
from app.services.conflict_service import conflict_service
from app.services.embedding_service import embedding_service
from app.services.extraction_service import extraction_service
from app.services.gemini_client import GeminiNotConfiguredError, GeminiServiceError
from app.services.graph_service import graph_service

router = APIRouter(prefix="/api/memories", tags=["Memories"])


@router.get("", response_model=List[MemoryRecord])
async def list_memories(
    workspace_id: str = Query(default="default"),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    search: Optional[str] = Query(default=None),
    entity: Optional[str] = Query(default=None),
    statement_type: Optional[str] = Query(default=None),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    """List memories for a workspace with search and status filters."""
    query: Dict[str, Any] = {"workspace_id": workspace_id}
    if status_filter and status_filter != "all":
        query["status"] = status_filter
    if entity:
        query["entity"] = {"$regex": re.escape(entity.strip()), "$options": "i"}
    if statement_type and statement_type != "all":
        query["statement_type"] = statement_type
    if search and search.strip():
        escaped = re.escape(search.strip())
        query["$or"] = [
            {"entity": {"$regex": escaped, "$options": "i"}},
            {"attribute": {"$regex": escaped, "$options": "i"}},
            {"value": {"$regex": escaped, "$options": "i"}},
            {"context": {"$regex": escaped, "$options": "i"}},
            {"source_reference": {"$regex": escaped, "$options": "i"}},
        ]

    cursor = db.memories.find(query, {"_id": 0}).sort("recorded_at", -1)
    docs = await cursor.to_list(length=500)
    return [MemoryRecord.model_validate(d) for d in docs]


@router.get("/timeline", response_model=List[TimelineEvent])
async def get_memory_timeline(
    workspace_id: str = Query(default="default"),
    limit: int = Query(default=100, ge=1, le=500),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    """Return chronological memory lifecycle events."""
    cursor = (
        db.timeline_events.find({"workspace_id": workspace_id}, {"_id": 0})
        .sort("timestamp", -1)
        .limit(limit)
    )
    docs = await cursor.to_list(length=limit)
    return [TimelineEvent.model_validate(d) for d in docs]


@router.get("/graph", response_model=KnowledgeGraphResponse)
async def get_memory_graph(
    workspace_id: str = Query(default="default"),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    """Return interactive entity-fact-relationship graph for React Flow."""
    return await graph_service.build_graph(db, workspace_id=workspace_id)


@router.get("/conflicts", response_model=List[ConflictRecord])
async def list_conflicts(
    workspace_id: str = Query(default="default"),
    resolution_status: Optional[str] = Query(default=None),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    """List conflict records (pending, approved, rejected, auto_resolved)."""
    query: Dict[str, Any] = {"workspace_id": workspace_id}
    if resolution_status and resolution_status != "all":
        query["resolution_status"] = resolution_status

    cursor = db.conflicts.find(query, {"_id": 0}).sort("created_at", -1)
    docs = await cursor.to_list(length=200)
    return [ConflictRecord.model_validate(d) for d in docs]


@router.get("/history/{memory_id}")
async def get_memory_history(
    memory_id: str,
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    """Return a memory's temporal lineage (predecessors, successors, and timeline events)."""
    doc = await db.memories.find_one({"memory_id": memory_id}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Memory not found")

    root = MemoryRecord.model_validate(doc)
    lineage: List[MemoryRecord] = [root]

    # Walk backwards via supersedes
    curr = root
    visited = {root.memory_id}
    while curr.supersedes and curr.supersedes not in visited:
        prev_doc = await db.memories.find_one({"memory_id": curr.supersedes}, {"_id": 0})
        if not prev_doc:
            break
        prev_mem = MemoryRecord.model_validate(prev_doc)
        lineage.insert(0, prev_mem)
        visited.add(prev_mem.memory_id)
        curr = prev_mem

    # Walk forwards via superseded_by
    curr = root
    while curr.superseded_by and curr.superseded_by not in visited:
        next_doc = await db.memories.find_one({"memory_id": curr.superseded_by}, {"_id": 0})
        if not next_doc:
            break
        next_mem = MemoryRecord.model_validate(next_doc)
        lineage.append(next_mem)
        visited.add(next_mem.memory_id)
        curr = next_mem

    evt_cursor = (
        db.timeline_events.find(
            {
                "$or": [
                    {"memory_id": {"$in": list(visited)}},
                    {"related_memory_ids": {"$in": list(visited)}},
                ]
            },
            {"_id": 0},
        )
        .sort("timestamp", 1)
    )
    events = [TimelineEvent.model_validate(e) for e in await evt_cursor.to_list(length=200)]

    return {
        "memory": root,
        "lineage": lineage,
        "events": events,
    }


@router.post("/extract", response_model=ExtractionResponse)
async def extract_memories(
    body: ExtractionRequest,
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    """Extract structured facts from a user message via Gemini API and save to MongoDB."""
    try:
        payload, saved = await extraction_service.extract_and_save(
            db=db,
            message=body.message,
            workspace_id=body.workspace_id,
            source_type=body.source_type,
            source_reference=body.source_reference,
            save_to_db=body.save_to_db,
        )
    except GeminiNotConfiguredError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except GeminiServiceError as exc:
        raise HTTPException(
            status_code=exc.http_status,
            detail=str(exc),
        ) from exc

    if saved:
        await embedding_service.sync_workspace(db, body.workspace_id)

    return ExtractionResponse(
        message=body.message,
        facts=payload.facts,
        saved_memories=saved,
        extraction_method="gemini",
    )


@router.post("/process", response_model=ProcessMemoryResponse)
async def process_memories(
    body: ProcessMemoryRequest,
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    """Extract (if message given) and run conflict detection & temporal reasoning."""
    if not body.message and not body.fact:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Either 'message' or 'fact' must be provided.",
        )

    facts = []
    source_text = body.message or ""
    extraction_method = "direct_fact"
    if body.fact is not None:
        facts = [body.fact]
        source_text = body.source_reference or f"{body.fact.entity} {body.fact.attribute} {body.fact.value}"
    elif body.message:
        try:
            payload = await extraction_service.extract_facts(
                message=body.message,
                source_type=body.source_type,
            )
            facts = payload.facts
            extraction_method = "gemini"
        except GeminiNotConfiguredError as exc:
            raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
        except GeminiServiceError as exc:
            raise HTTPException(status_code=exc.http_status, detail=str(exc)) from exc

    source_id = f"src_{uuid.uuid4().hex[:10]}"
    results: List[FactProcessResult] = []
    for fact in facts:
        res = await conflict_service.process_fact(
            db=db,
            fact=fact,
            workspace_id=body.workspace_id,
            source_id=source_id,
            source_reference=body.source_reference or source_text,
            extraction_method=extraction_method,
            source_text=source_text,
        )
        results.append(res)

    await embedding_service.sync_workspace(db, body.workspace_id)
    return ProcessMemoryResponse(workspace_id=body.workspace_id, results=results)


@router.post("/resolve", response_model=ResolveConflictResponse)
async def resolve_conflict(
    body: ResolveConflictRequest,
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    """Approve or reject a pending conflict and resume memory persistence safely."""
    try:
        resolved, created_mem, updated_mems = await conflict_service.resolve_conflict(
            db=db,
            conflict_id=body.conflict_id,
            action=body.action,
            note=body.note,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    await embedding_service.sync_workspace(db, resolved.workspace_id)
    return ResolveConflictResponse(
        conflict=resolved,
        created_memory=created_mem,
        updated_memories=updated_mems,
        message=f"Conflict '{resolved.conflict_id}' resolved with action '{body.action}'.",
    )


@router.get("/{memory_id}", response_model=MemoryRecord)
async def get_memory_by_id(
    memory_id: str,
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    """Fetch a single memory record by its memory_id."""
    doc = await db.memories.find_one({"memory_id": memory_id}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Memory not found")
    return MemoryRecord.model_validate(doc)
