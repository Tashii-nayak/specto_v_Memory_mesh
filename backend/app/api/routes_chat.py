"""Context-aware chatbot endpoint powered by the 7-node LangGraph workflow."""

from __future__ import annotations

import uuid
from typing import List

from fastapi import APIRouter, Depends, Query
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.db.mongodb import get_database
from app.models.memory import ChatHistoryItem, ChatRequest, ChatResponse, utc_now_iso
from app.workflows.memory_workflow import MemoryLangGraphWorkflow

router = APIRouter(prefix="/api/chat", tags=["Chat"])


@router.post("", response_model=ChatResponse)
async def chat_with_memory(
    body: ChatRequest,
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    """Execute the full LangGraph workflow and persist conversation messages."""
    workflow = MemoryLangGraphWorkflow(db=db)
    state = await workflow.run(
        user_message=body.message,
        workspace_id=body.workspace_id,
        source_type=body.source_type,
    )

    now = utc_now_iso()
    is_demo = body.workspace_id == "demo"
    user_msg_id = f"msg_{uuid.uuid4().hex[:12]}"
    assistant_msg_id = f"msg_{uuid.uuid4().hex[:12]}"

    extracted_facts = state.get("extracted_facts") or []
    decisions = state.get("process_results") or []
    pending = state.get("pending_confirmations") or []
    supporting = state.get("supporting_memories") or []
    trace = state.get("trace") or []

    await db.chat_messages.insert_one(
        {
            "message_id": user_msg_id,
            "workspace_id": body.workspace_id,
            "role": "user",
            "content": body.message,
            "extracted_facts": [],
            "decisions": [],
            "supporting_memory_ids": [],
            "pending_conflict_ids": [],
            "workflow_trace": [],
            "created_at": now,
            "is_demo": is_demo,
        }
    )

    assistant_doc = {
        "message_id": assistant_msg_id,
        "workspace_id": body.workspace_id,
        "role": "assistant",
        "content": state.get("assistant_response", ""),
        "extracted_facts": [f.model_dump() for f in extracted_facts],
        "decisions": [
            {
                "decision": r.decision.value,
                "reason": r.reason,
                "entity": r.fact.entity,
                "attribute": r.fact.attribute,
                "value": r.fact.value,
                "confidence": r.confidence,
                "created_memory_id": r.created_memory.memory_id if r.created_memory else None,
                "conflict_id": r.conflict_record.conflict_id if r.conflict_record else None,
            }
            for r in decisions
        ],
        "supporting_memory_ids": [m.memory_id for m in supporting],
        "pending_conflict_ids": [c.conflict_id for c in pending],
        "workflow_trace": [t.model_dump() for t in trace],
        "created_at": utc_now_iso(),
        "is_demo": is_demo,
    }
    await db.chat_messages.insert_one(assistant_doc)

    return ChatResponse(
        message_id=assistant_msg_id,
        workspace_id=body.workspace_id,
        user_message=body.message,
        assistant_response=state.get("assistant_response", ""),
        intent=state.get("intent", "query"),
        extracted_facts=extracted_facts,
        decisions=decisions,
        pending_confirmations=pending,
        supporting_memories=supporting,
        workflow_trace=trace,
        response_mode=state.get("response_mode", "fallback"),
        warning=state.get("warning"),
        created_at=assistant_doc["created_at"],
    )


@router.get("/history", response_model=List[ChatHistoryItem])
async def get_chat_history(
    workspace_id: str = Query(default="default"),
    limit: int = Query(default=100, ge=1, le=500),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    """Fetch stored chat history for a workspace."""
    cursor = (
        db.chat_messages.find({"workspace_id": workspace_id}, {"_id": 0})
        .sort("created_at", 1)
        .limit(limit)
    )
    docs = await cursor.to_list(length=limit)
    return [ChatHistoryItem.model_validate(d) for d in docs]
