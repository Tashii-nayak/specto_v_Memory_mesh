"""LangGraph workflow orchestrating extraction, retrieval, conflict detection, and chat response."""

from __future__ import annotations

import logging
import re
import uuid
from typing import Any, Dict, List, Optional, TypedDict

from langgraph.graph import END, START, StateGraph
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.models.memory import (
    ConflictLLMDecision,
    ConflictRecord,
    DecisionType,
    ExtractedFact,
    FactProcessResult,
    MemoryRecord,
    MemoryStatus,
    StatementType,
    WorkflowTraceStep,
)
from app.services.conflict_service import ConflictResolutionService, conflict_service
from app.services.extraction_service import MemoryExtractionService, extraction_service
from app.services.gemini_client import GeminiClient, GeminiNotConfiguredError, GeminiServiceError, gemini_client
from app.services.retrieval_service import RetrievalService, detect_temporal_focus, retrieval_service

logger = logging.getLogger(__name__)

CHAT_SYSTEM_PROMPT = """You are MemoryMesh, a conflict-aware long-term AI memory assistant.
Answer the user's message accurately using ONLY the provided retrieved memories and memory-processing results.

Strict grounding rules:
1. For present-tense questions, prioritize ACTIVE memories.
2. For past-tense questions ("previously", "used to", "before"), prioritize HISTORICAL memories.
3. Never present INFERRED memories (statement_type="inferred") as confirmed facts — explicitly qualify them as inferred.
4. If a memory is DISPUTED or awaiting confirmation, mention that it is currently disputed/pending confirmation.
5. Reference supporting memory IDs in square brackets, e.g. [mem_abc123].
6. If no relevant memory is available, clearly state that MemoryMesh does not have that information stored rather than fabricating an answer.
7. If facts were extracted, updated, coexisted, rejected, or flagged for confirmation, summarize those memory actions clearly."""


class MemoryGraphState(TypedDict, total=False):
    workspace_id: str
    user_message: str
    source_type: str
    intent: str
    temporal_focus: str
    extracted_facts: List[ExtractedFact]
    candidate_memories: Dict[int, List[MemoryRecord]]
    classified_decisions: Dict[int, ConflictLLMDecision]
    supporting_memories: List[MemoryRecord]
    immediate_indices: List[int]
    confirmation_indices: List[int]
    process_results: List[FactProcessResult]
    pending_confirmations: List[ConflictRecord]
    assistant_response: str
    response_mode: str
    warning: Optional[str]
    trace: List[WorkflowTraceStep]


class MemoryLangGraphWorkflow:
    """Compiled LangGraph StateGraph implementing MemoryMesh's 7-node pipeline."""

    def __init__(
        self,
        db: AsyncIOMotorDatabase,
        extractor: Optional[MemoryExtractionService] = None,
        retriever: Optional[RetrievalService] = None,
        resolver: Optional[ConflictResolutionService] = None,
        client: Optional[GeminiClient] = None,
    ) -> None:
        self.db = db
        self.extractor = extractor or extraction_service
        self.retriever = retriever or retrieval_service
        self.resolver = resolver or conflict_service
        self.client = client or gemini_client
        self.graph = self._build_graph()

    def _build_graph(self):
        builder = StateGraph(MemoryGraphState)

        builder.add_node("extract_facts", self.extract_facts)
        builder.add_node("retrieve_memories", self.retrieve_memories)
        builder.add_node("detect_conflicts", self.detect_conflicts)
        builder.add_node("classify_decision", self.classify_decision)
        builder.add_node("update_memory", self.update_memory)
        builder.add_node("request_confirmation", self.request_confirmation)
        builder.add_node("generate_response", self.generate_response)

        builder.add_edge(START, "extract_facts")
        builder.add_edge("extract_facts", "retrieve_memories")
        builder.add_conditional_edges(
            "retrieve_memories",
            self._route_after_retrieval,
            {
                "detect_conflicts": "detect_conflicts",
                "generate_response": "generate_response",
            },
        )
        builder.add_edge("detect_conflicts", "classify_decision")
        builder.add_conditional_edges(
            "classify_decision",
            self._route_after_classification,
            {
                "update_memory": "update_memory",
                "request_confirmation": "request_confirmation",
                "generate_response": "generate_response",
            },
        )
        builder.add_conditional_edges(
            "update_memory",
            self._route_after_update,
            {
                "request_confirmation": "request_confirmation",
                "generate_response": "generate_response",
            },
        )
        builder.add_edge("request_confirmation", "generate_response")
        builder.add_edge("generate_response", END)

        return builder.compile()

    @staticmethod
    def _route_after_retrieval(state: MemoryGraphState) -> str:
        facts = state.get("extracted_facts") or []
        return "detect_conflicts" if facts else "generate_response"

    @staticmethod
    def _route_after_classification(state: MemoryGraphState) -> str:
        immediate = state.get("immediate_indices") or []
        confirm = state.get("confirmation_indices") or []
        if immediate:
            return "update_memory"
        if confirm:
            return "request_confirmation"
        return "generate_response"

    @staticmethod
    def _route_after_update(state: MemoryGraphState) -> str:
        confirm = state.get("confirmation_indices") or []
        return "request_confirmation" if confirm else "generate_response"

    async def extract_facts(self, state: MemoryGraphState) -> Dict[str, Any]:
        """Node 1: Extract structured facts from incoming user message."""
        trace = list(state.get("trace") or [])
        message = state["user_message"]
        source_type = state.get("source_type", "user_message")
        warning = state.get("warning")

        is_question = message.strip().endswith("?") or bool(
            re.match(r"^\s*(where|what|who|when|which|how|do i|did i|have i)\b", message, re.IGNORECASE)
        )

        facts: List[ExtractedFact] = []
        if self.client.is_configured:
            try:
                payload = await self.extractor.extract_facts(message=message, source_type=source_type)
                facts = payload.facts
                intent = "query" if (payload.is_question_only or not facts) else "memory_ingestion"
            except (GeminiNotConfiguredError, GeminiServiceError) as exc:
                warning = str(exc)
                intent = "query" if is_question else "memory_ingestion"
        else:
            intent = "query" if is_question else "memory_ingestion"
            warning = (
                "GEMINI_API_KEY is not configured. Query retrieval ran normally using deterministic fallback mode; "
                "set GEMINI_API_KEY in backend/.env to enable Gemini fact extraction and synthesis."
            )

        trace.append(
            WorkflowTraceStep(
                node="extract_facts",
                status="completed",
                detail=f"Intent='{intent}', extracted {len(facts)} fact(s)",
            )
        )
        return {
            "extracted_facts": facts,
            "intent": intent,
            "warning": warning,
            "trace": trace,
        }

    async def retrieve_memories(self, state: MemoryGraphState) -> Dict[str, Any]:
        """Node 2: Retrieve relevant memories using metadata + FAISS hybrid search."""
        trace = list(state.get("trace") or [])
        workspace_id = state.get("workspace_id", "default")
        query = state["user_message"]
        facts = state.get("extracted_facts") or []

        temporal_focus, supporting = await self.retriever.retrieve_for_query(
            self.db,
            workspace_id=workspace_id,
            query=query,
            top_k=8,
        )

        candidate_map: Dict[int, List[MemoryRecord]] = {}
        for idx, fact in enumerate(facts):
            candidate_map[idx] = await self.retriever.retrieve_for_fact(
                self.db,
                workspace_id=workspace_id,
                fact=fact,
            )

        trace.append(
            WorkflowTraceStep(
                node="retrieve_memories",
                status="completed",
                detail=f"Temporal focus='{temporal_focus}', retrieved {len(supporting)} supporting memory(ies)",
            )
        )
        return {
            "temporal_focus": temporal_focus,
            "supporting_memories": supporting,
            "candidate_memories": candidate_map,
            "trace": trace,
        }

    async def detect_conflicts(self, state: MemoryGraphState) -> Dict[str, Any]:
        """Node 3: Evaluate conflicts for each extracted fact against candidate memories."""
        trace = list(state.get("trace") or [])
        facts = state.get("extracted_facts") or []
        candidate_map = state.get("candidate_memories") or {}
        message = state["user_message"]

        decisions: Dict[int, ConflictLLMDecision] = {}
        for idx, fact in enumerate(facts):
            candidates = candidate_map.get(idx, [])
            decisions[idx] = await self.resolver.classify_with_gemini_fallback(
                fact=fact,
                candidates=candidates,
                source_text=message,
            )

        trace.append(
            WorkflowTraceStep(
                node="detect_conflicts",
                status="completed",
                detail=f"Evaluated {len(decisions)} fact(s) for conflicts",
            )
        )
        return {"classified_decisions": decisions, "trace": trace}

    async def classify_decision(self, state: MemoryGraphState) -> Dict[str, Any]:
        """Node 4: Partition facts into immediate execution vs confirmation required."""
        trace = list(state.get("trace") or [])
        decisions = state.get("classified_decisions") or {}

        immediate_indices: List[int] = []
        confirmation_indices: List[int] = []
        for idx, dec in decisions.items():
            if dec.decision == DecisionType.NEEDS_CONFIRMATION or dec.requires_confirmation:
                confirmation_indices.append(idx)
            else:
                immediate_indices.append(idx)

        summary = ", ".join(
            f"#{i}:{decisions[i].decision.value}" for i in sorted(decisions.keys())
        )
        trace.append(
            WorkflowTraceStep(
                node="classify_decision",
                status="completed",
                detail=f"Decisions: [{summary}]",
            )
        )
        return {
            "immediate_indices": immediate_indices,
            "confirmation_indices": confirmation_indices,
            "trace": trace,
        }

    async def update_memory(self, state: MemoryGraphState) -> Dict[str, Any]:
        """Node 5: Persist ADD / UPDATE / COEXIST / REJECT decisions safely in MongoDB."""
        trace = list(state.get("trace") or [])
        workspace_id = state.get("workspace_id", "default")
        message = state["user_message"]
        facts = state.get("extracted_facts") or []
        immediate_indices = state.get("immediate_indices") or []
        results = list(state.get("process_results") or [])
        source_id = f"src_{uuid.uuid4().hex[:10]}"

        for idx in immediate_indices:
            res = await self.resolver.process_fact(
                db=self.db,
                fact=facts[idx],
                workspace_id=workspace_id,
                source_id=source_id,
                source_reference=message,
                extraction_method="gemini",
                source_text=message,
            )
            results.append(res)

        trace.append(
            WorkflowTraceStep(
                node="update_memory",
                status="completed",
                detail=f"Applied {len(immediate_indices)} immediate memory decision(s)",
            )
        )
        return {"process_results": results, "trace": trace}

    async def request_confirmation(self, state: MemoryGraphState) -> Dict[str, Any]:
        """Node 6: Persist pending confirmation conflicts without overwriting active memories."""
        trace = list(state.get("trace") or [])
        workspace_id = state.get("workspace_id", "default")
        message = state["user_message"]
        facts = state.get("extracted_facts") or []
        confirmation_indices = state.get("confirmation_indices") or []
        results = list(state.get("process_results") or [])
        pending = list(state.get("pending_confirmations") or [])
        source_id = f"src_{uuid.uuid4().hex[:10]}"

        for idx in confirmation_indices:
            res = await self.resolver.process_fact(
                db=self.db,
                fact=facts[idx],
                workspace_id=workspace_id,
                source_id=source_id,
                source_reference=message,
                extraction_method="gemini",
                source_text=message,
            )
            results.append(res)
            if res.conflict_record:
                pending.append(res.conflict_record)

        trace.append(
            WorkflowTraceStep(
                node="request_confirmation",
                status="completed",
                detail=f"Queued {len(pending)} pending confirmation(s) for user review",
            )
        )
        return {
            "process_results": results,
            "pending_confirmations": pending,
            "trace": trace,
        }

    async def generate_response(self, state: MemoryGraphState) -> Dict[str, Any]:
        """Node 7: Generate grounded context-aware response citing memory IDs."""
        trace = list(state.get("trace") or [])
        workspace_id = state.get("workspace_id", "default")
        user_message = state["user_message"]
        temporal_focus = state.get("temporal_focus") or detect_temporal_focus(user_message)
        supporting = list(state.get("supporting_memories") or [])
        results = list(state.get("process_results") or [])
        pending = list(state.get("pending_confirmations") or [])

        # Refresh supporting memories if new memories were just written
        if results and any(r.created_memory is not None for r in results):
            _, supporting = await self.retriever.retrieve_for_query(
                self.db, workspace_id=workspace_id, query=user_message, top_k=8
            )

        mem_context = [
            {
                "memory_id": m.memory_id,
                "entity": m.entity,
                "attribute": m.attribute,
                "value": m.value,
                "relationship": m.relationship,
                "context": m.context,
                "status": m.status.value,
                "statement_type": m.statement_type.value,
                "valid_from": m.valid_from,
                "valid_to": m.valid_to,
                "confidence": m.confidence,
            }
            for m in supporting
        ]
        decision_context = [
            {
                "entity": r.fact.entity,
                "attribute": r.fact.attribute,
                "value": r.fact.value,
                "decision": r.decision.value,
                "reason": r.reason,
                "created_memory_id": r.created_memory.memory_id if r.created_memory else None,
                "superseded_memory_ids": [m.memory_id for m in r.superseded_memories],
                "conflict_id": r.conflict_record.conflict_id if r.conflict_record else None,
            }
            for r in results
        ]

        answer = ""
        used_gemini = False
        warning = state.get("warning")
        if self.client.is_configured:
            prompt = (
                f"User message: {user_message}\n"
                f"Detected temporal focus: {temporal_focus}\n"
                f"Retrieved memories (sorted by relevance & tense): {mem_context}\n"
                f"Memory processing decisions from this turn: {decision_context}\n"
                f"Pending confirmations count: {len(pending)}\n\n"
                "Provide a clear, concise, grounded response."
            )
            try:
                answer = await self.client.generate_text(
                    prompt=prompt,
                    system_instruction=CHAT_SYSTEM_PROMPT,
                    temperature=0.2,
                )
                if answer:
                    used_gemini = True
            except (GeminiNotConfiguredError, GeminiServiceError) as exc:
                warning = f"{exc} Deterministic fallback mode was used."

        if not answer:
            answer = self._build_deterministic_grounded_response(
                user_message=user_message,
                temporal_focus=temporal_focus,
                supporting=supporting,
                results=results,
                pending=pending,
            )
            if not warning:
                warning = (
                    "Deterministic fallback mode active: Gemini did not generate a response."
                )
            elif "fallback" not in warning.lower():
                warning = f"{warning} Deterministic fallback mode was used."

        response_mode = "gemini" if used_gemini else "fallback"
        mode_label = "Gemini" if used_gemini else "deterministic fallback"
        trace.append(
            WorkflowTraceStep(
                node="generate_response",
                status="completed",
                detail=f"Generated grounded response via {mode_label} citing {len(supporting)} memory(ies)",
            )
        )
        return {
            "supporting_memories": supporting,
            "assistant_response": answer,
            "response_mode": response_mode,
            "warning": warning,
            "trace": trace,
        }

    @staticmethod
    def _build_deterministic_grounded_response(
        user_message: str,
        temporal_focus: str,
        supporting: List[MemoryRecord],
        results: List[FactProcessResult],
        pending: List[ConflictRecord],
    ) -> str:
        """Build a strictly grounded response from retrieved memories and decisions."""
        lines: List[str] = []

        if results:
            for r in results:
                if r.decision == DecisionType.ADD and r.created_memory:
                    lines.append(
                        f"Stored new memory: {r.fact.entity} {r.fact.relationship.replace('_', ' ')} "
                        f"{r.fact.value} [{r.created_memory.memory_id}]."
                    )
                elif r.decision == DecisionType.UPDATE and r.created_memory:
                    old_vals = ", ".join(f"'{m.value}' [{m.memory_id}]" for m in r.superseded_memories)
                    lines.append(
                        f"Updated {r.fact.entity} {r.fact.attribute}: marked {old_vals} as historical "
                        f"and set current value to {r.fact.value} [{r.created_memory.memory_id}]."
                    )
                elif r.decision == DecisionType.COEXIST:
                    if r.created_memory:
                        lines.append(
                            f"Recorded coexisting memory ({r.fact.context}): {r.fact.entity} "
                            f"{r.fact.relationship.replace('_', ' ')} {r.fact.value} [{r.created_memory.memory_id}]."
                        )
                    else:
                        lines.append(f"Memory already recorded: {r.fact.entity} {r.fact.attribute} = {r.fact.value}.")
                elif r.decision == DecisionType.REJECT:
                    lines.append(f"Rejected incoming claim '{r.fact.value}': {r.reason}")
                elif r.decision == DecisionType.NEEDS_CONFIRMATION and r.conflict_record:
                    lines.append(
                        f"Confirmation needed ({r.conflict_record.conflict_id}): {r.reason} "
                        f"Existing record was not overwritten."
                    )
            return " ".join(lines)

        # Query response grounded in retrieved memories
        if not supporting:
            return (
                "I do not have any stored memories matching that question yet. "
                "Share a fact in chat or load the Demo Workspace to explore conflict-aware retrieval."
            )

        q = user_message.lower()
        target_status = MemoryStatus.HISTORICAL if temporal_focus == "past" else MemoryStatus.ACTIVE
        preferred = [m for m in supporting if m.status == target_status]
        pool = preferred or supporting

        # Check specific employment / location questions cleanly
        if "work" in q or "employer" in q or "company" in q:
            emp = [m for m in pool if m.attribute in {"employer", "company", "organization"}]
            if not emp:
                emp = [m for m in pool if m.attribute == "work_location"]
            if emp:
                top = emp[0]
                verb = "previously worked" if top.status == MemoryStatus.HISTORICAL else "currently work"
                inferred_note = (
                    " (inferred, not explicitly confirmed)"
                    if top.statement_type == StatementType.INFERRED
                    else ""
                )
                return f"You {verb} at {top.value}{inferred_note} [{top.memory_id}]."

        top = pool[0]
        status_label = top.status.value
        inferred_note = (
            " (inferred)" if top.statement_type == StatementType.INFERRED else ""
        )
        extras = ", ".join(
            f"{m.entity} {m.relationship.replace('_', ' ')} {m.value} ({m.status.value}) [{m.memory_id}]"
            for m in pool[:3]
        )
        return f"Based on your {status_label} memory{inferred_note}: {extras}."

    async def run(
        self,
        user_message: str,
        workspace_id: str = "default",
        source_type: str = "user_message",
    ) -> MemoryGraphState:
        """Execute the compiled LangGraph workflow end-to-end."""
        initial_state: MemoryGraphState = {
            "workspace_id": workspace_id,
            "user_message": user_message,
            "source_type": source_type,
            "trace": [],
            "process_results": [],
            "pending_confirmations": [],
        }
        return await self.graph.ainvoke(initial_state)
