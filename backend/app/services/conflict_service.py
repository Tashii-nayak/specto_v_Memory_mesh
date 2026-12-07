"""Hybrid rule-based and Gemini-powered conflict resolution & temporal reasoning engine."""

from __future__ import annotations

import logging
import re
import uuid
from typing import Dict, List, Optional, Tuple

from motor.motor_asyncio import AsyncIOMotorDatabase

from app.models.memory import (
    ConflictLLMDecision,
    ConflictRecord,
    DecisionType,
    ExtractedFact,
    FactProcessResult,
    MemoryRecord,
    MemoryStatus,
    ResolutionStatus,
    StatementType,
    TimelineEvent,
    TimelineEventType,
    utc_now_iso,
)
from app.services.extraction_service import MemoryExtractionService
from app.services.gemini_client import GeminiClient, GeminiNotConfiguredError, GeminiServiceError, gemini_client
from app.services.retrieval_service import RetrievalService, retrieval_service

logger = logging.getLogger(__name__)

# Attributes where multiple distinct values naturally coexist for the same entity.
MULTI_VALUED_ATTRIBUTES = {
    "likes",
    "preference",
    "skill",
    "skills",
    "programming_language",
    "language",
    "hobby",
    "interest",
    "tool",
    "framework",
    "project",
    "certification",
    "award",
    "education",
    "degree",
    "studied_at",
    "visited",
    "friend",
    "colleague",
}

# Attribute equivalence groups that represent the same single-valued slot.
ATTRIBUTE_EQUIVALENCE_GROUPS = [
    {"employer", "company", "organization", "workplace", "works_at"},
    {"residence", "home_location", "lives_in", "home_city"},
    {"work_location", "office_location", "work_city"},
    {"job_title", "role", "position", "title"},
    {"python_version", "runtime_version", "version"},
]

TRANSITION_TEXT_RE = re.compile(
    r"\b(left|quit|resigned|departed|after leaving|moved from|switched from|migrated from|upgraded from|replaced|instead of|no longer)\b",
    re.IGNORECASE,
)

NEGATION_TEXT_RE = re.compile(
    r"\b(never|not true|didn't|did not|don't|do not|isn't|is not|false|incorrect|wrong)\b",
    re.IGNORECASE,
)

CONFLICT_SYSTEM_PROMPT = """You are MemoryMesh's Conflict Classification Engine.
Compare a newly extracted memory fact against existing candidate memories for the same workspace.
Do NOT conflate two facts merely because their words are similar.

Allowed decisions:
- ADD: No conflict; new independent fact.
- UPDATE: New fact clearly supersedes an existing fact AND transition/replacement is explicitly established.
- COEXIST: Both facts can be true at the same time (different contexts, different attributes like residence vs work_location, or multi-valued preferences/skills like liking Python and liking Java).
- REJECT: New fact is unreliable (e.g., low-confidence inferred statement contradicting a high-confidence explicit fact).
- NEEDS_CONFIRMATION: Same entity + same single-valued attribute with a conflicting value or negation where replacement/correction is NOT explicitly established (e.g., Server A uses Python 3.10 vs Python 3.12 without migration details, or denying a prior explicit fact).

Return strictly valid JSON matching ConflictLLMDecision."""


def _canonical_attribute(attribute: str) -> str:
    attr = attribute.strip().lower()
    for idx, group in enumerate(ATTRIBUTE_EQUIVALENCE_GROUPS):
        if attr in group:
            return f"group_{idx}"
    return attr


def _same_entity(a: str, b: str) -> bool:
    return a.strip().lower() == b.strip().lower()


def _same_value(a: str, b: str) -> bool:
    return a.strip().lower() == b.strip().lower()


class ConflictResolutionService:
    """Evaluates conflicts deterministically + via Gemini and executes safe DB mutations."""

    def __init__(
        self,
        client: Optional[GeminiClient] = None,
        retriever: Optional[RetrievalService] = None,
    ) -> None:
        self.client = client or gemini_client
        self.retriever = retriever or retrieval_service

    def classify_deterministic(
        self,
        fact: ExtractedFact,
        candidates: List[MemoryRecord],
        source_text: str = "",
    ) -> Optional[ConflictLLMDecision]:
        """Apply deterministic rules for clear cases; return None if ambiguous."""
        active_or_disputed = [
            m for m in candidates if m.status in {MemoryStatus.ACTIVE, MemoryStatus.DISPUTED}
        ]
        same_entity_memories = [m for m in active_or_disputed if _same_entity(m.entity, fact.entity)]

        if not same_entity_memories:
            return ConflictLLMDecision(
                decision=DecisionType.ADD,
                reason="No existing active memories conflict with this entity and attribute.",
                conflicting_memory_ids=[],
                confidence=fact.confidence,
                evidence="No matching active memory found.",
                requires_confirmation=False,
                conflict_type="none",
            )

        fact_attr_key = _canonical_attribute(fact.attribute)
        same_attr_memories = [
            m for m in same_entity_memories if _canonical_attribute(m.attribute) == fact_attr_key
        ]

        # Check explicit negation first (e.g., "User never worked at Google")
        is_negation = fact.is_negation or bool(NEGATION_TEXT_RE.search(source_text))
        if is_negation:
            matching_targets = [
                m
                for m in same_entity_memories
                if _same_value(m.value, fact.value)
                or (fact.replaces_value and _same_value(m.value, fact.replaces_value))
                or _canonical_attribute(m.attribute) == fact_attr_key
            ]
            if matching_targets:
                target_ids = [m.memory_id for m in matching_targets]
                # Low-confidence inferred negation against high-confidence explicit fact -> REJECT
                if fact.statement_type == StatementType.INFERRED and any(
                    m.statement_type == StatementType.EXPLICIT and m.confidence >= 0.85
                    for m in matching_targets
                ):
                    return ConflictLLMDecision(
                        decision=DecisionType.REJECT,
                        reason="Low-confidence inferred negation cannot override an explicit high-confidence memory.",
                        conflicting_memory_ids=target_ids,
                        confidence=0.9,
                        evidence=f"Negation '{fact.value}' conflicts with explicit record(s).",
                        requires_confirmation=False,
                        conflict_type="inferred_contradiction",
                    )
                return ConflictLLMDecision(
                    decision=DecisionType.NEEDS_CONFIRMATION,
                    reason="Negation directly contradicts an existing active memory and requires user confirmation.",
                    conflicting_memory_ids=target_ids,
                    confidence=0.88,
                    evidence=f"Existing record '{matching_targets[0].value}' negated by '{source_text or fact.value}'.",
                    requires_confirmation=True,
                    conflict_type="direct_negation",
                )

        # If no same-attribute active memories exist, check if contexts overlap incompatibly or coexist
        if not same_attr_memories:
            # Different attributes (e.g. lives_in Ranchi vs works_in Delhi) coexist!
            return ConflictLLMDecision(
                decision=DecisionType.COEXIST,
                reason=(
                    f"New attribute '{fact.attribute}' in context '{fact.context}' "
                    f"does not conflict with existing attributes for {fact.entity}."
                ),
                conflicting_memory_ids=[],
                confidence=0.94,
                evidence="Distinct attributes and compatible contexts.",
                requires_confirmation=False,
                conflict_type="compatible_context",
            )

        # Same entity + same canonical attribute
        exact_dup = [
            m
            for m in same_attr_memories
            if _same_value(m.value, fact.value) and m.context == fact.context
        ]
        if exact_dup:
            return ConflictLLMDecision(
                decision=DecisionType.COEXIST,
                reason=f"Fact '{fact.entity} {fact.attribute} = {fact.value}' is already recorded.",
                conflicting_memory_ids=[exact_dup[0].memory_id],
                confidence=0.97,
                evidence="Duplicate active memory already stored.",
                requires_confirmation=False,
                conflict_type="duplicate_fact",
            )

        # Multi-valued attributes (likes Python & likes Java) coexist unless explicit negation
        if fact.attribute in MULTI_VALUED_ATTRIBUTES:
            return ConflictLLMDecision(
                decision=DecisionType.COEXIST,
                reason=f"Attribute '{fact.attribute}' supports multiple coexisting values.",
                conflicting_memory_ids=[],
                confidence=0.95,
                evidence=f"Multi-valued attribute '{fact.attribute}' allows '{fact.value}' alongside existing values.",
                requires_confirmation=False,
                conflict_type="multi_valued_coexistence",
            )

        # Different contexts on the same attribute can coexist (e.g., primary vs secondary) if distinct
        different_context_only = all(
            m.context != fact.context and m.context != "general" and fact.context != "general"
            for m in same_attr_memories
        )
        if different_context_only and not fact.transition_cue and not fact.replaces_value:
            # Let Gemini decide if available; otherwise treat distinct contexts carefully
            return None

        # Check for explicit transition/replacement cue (e.g., "left Google and joined Microsoft")
        has_transition = fact.transition_cue or bool(fact.replaces_value) or bool(
            TRANSITION_TEXT_RE.search(source_text)
        )
        differing_memories = [m for m in same_attr_memories if not _same_value(m.value, fact.value)]
        if not differing_memories:
            return ConflictLLMDecision(
                decision=DecisionType.COEXIST,
                reason="Matching value already exists.",
                conflicting_memory_ids=[same_attr_memories[0].memory_id],
                confidence=0.95,
                evidence="Values match.",
                requires_confirmation=False,
                conflict_type="duplicate_fact",
            )

        # If explicit transition AND new fact is explicit
        if has_transition and fact.statement_type == StatementType.EXPLICIT:
            if fact.replaces_value:
                targeted = [
                    m for m in differing_memories if _same_value(m.value, fact.replaces_value)
                ] or differing_memories
            else:
                targeted = differing_memories
            return ConflictLLMDecision(
                decision=DecisionType.UPDATE,
                reason=(
                    f"Explicit state transition detected: replacing "
                    f"{', '.join(m.value for m in targeted)} with {fact.value}."
                ),
                conflicting_memory_ids=[m.memory_id for m in targeted],
                confidence=0.94,
                evidence=fact.raw_excerpt or source_text or "Explicit transition cue provided.",
                requires_confirmation=False,
                conflict_type="temporal_supersession",
            )

        # If inferred fact conflicts with explicit active fact -> REJECT
        if fact.statement_type == StatementType.INFERRED and any(
            m.statement_type == StatementType.EXPLICIT for m in differing_memories
        ):
            return ConflictLLMDecision(
                decision=DecisionType.REJECT,
                reason="Inferred statement conflicts with an explicit active memory.",
                conflicting_memory_ids=[m.memory_id for m in differing_memories],
                confidence=0.88,
                evidence="Explicit active memories take precedence over unconfirmed inferences.",
                requires_confirmation=False,
                conflict_type="inferred_vs_explicit",
            )

        # Same entity + same single-valued attribute + differing value WITHOUT explicit replacement
        return ConflictLLMDecision(
            decision=DecisionType.NEEDS_CONFIRMATION,
            reason=(
                f"Conflicting value for {fact.entity}.{fact.attribute}: existing '{differing_memories[0].value}' "
                f"vs new '{fact.value}' without explicit transition or deprecation."
            ),
            conflicting_memory_ids=[m.memory_id for m in differing_memories],
            confidence=0.86,
            evidence=f"Existing active value '{differing_memories[0].value}' differs from '{fact.value}'.",
            requires_confirmation=True,
            conflict_type="value_contradiction",
        )

    async def classify_with_gemini_fallback(
        self,
        fact: ExtractedFact,
        candidates: List[MemoryRecord],
        source_text: str = "",
    ) -> ConflictLLMDecision:
        """Use deterministic rules first; call Gemini for ambiguous semantic cases."""
        rule_decision = self.classify_deterministic(fact, candidates, source_text=source_text)
        if rule_decision is not None:
            return rule_decision

        # Ambiguous semantic case: ask Gemini for structured decision JSON
        candidate_summary = [
            {
                "memory_id": m.memory_id,
                "entity": m.entity,
                "attribute": m.attribute,
                "value": m.value,
                "context": m.context,
                "status": m.status.value,
                "valid_from": m.valid_from,
                "valid_to": m.valid_to,
                "statement_type": m.statement_type.value,
                "confidence": m.confidence,
            }
            for m in candidates
        ]
        prompt = (
            f"Source text: {source_text}\n"
            f"New fact: {fact.model_dump_json()}\n"
            f"Existing candidate memories: {candidate_summary}\n"
            "Classify the conflict decision."
        )
        try:
            llm_decision = await self.client.generate_json(
                prompt=prompt,
                schema=ConflictLLMDecision,
                system_instruction=CONFLICT_SYSTEM_PROMPT,
                temperature=0.05,
            )
            # Enforce safety guardrail: ensure IDs only reference valid candidates
            valid_ids = {m.memory_id for m in candidates}
            llm_decision.conflicting_memory_ids = [
                mid for mid in llm_decision.conflicting_memory_ids if mid in valid_ids
            ]
            if llm_decision.decision == DecisionType.NEEDS_CONFIRMATION:
                llm_decision.requires_confirmation = True
            return llm_decision
        except (GeminiNotConfiguredError, GeminiServiceError) as exc:
            logger.info("Gemini conflict fallback unavailable (%s); defaulting to NEEDS_CONFIRMATION", exc)
            active_ids = [m.memory_id for m in candidates if m.status == MemoryStatus.ACTIVE]
            return ConflictLLMDecision(
                decision=DecisionType.NEEDS_CONFIRMATION,
                reason="Ambiguous semantic overlap detected; requesting user confirmation.",
                conflicting_memory_ids=active_ids[:3],
                confidence=0.75,
                evidence="Distinct contexts on matching attribute require human review.",
                requires_confirmation=True,
                conflict_type="semantic_ambiguity",
            )

    async def process_fact(
        self,
        db: AsyncIOMotorDatabase,
        fact: ExtractedFact,
        workspace_id: str = "default",
        source_id: Optional[str] = None,
        source_reference: str = "",
        extraction_method: str = "gemini",
        source_text: str = "",
    ) -> FactProcessResult:
        """Run retrieval, conflict detection, decision classification, and safe persistence."""
        src_id = source_id or f"src_{uuid.uuid4().hex[:10]}"
        src_ref = source_reference or source_text or f"{fact.entity} {fact.attribute} {fact.value}"
        is_demo = workspace_id == "demo"

        candidates = await self.retriever.retrieve_for_fact(db, workspace_id, fact)
        decision = await self.classify_with_gemini_fallback(
            fact=fact,
            candidates=candidates,
            source_text=source_text or src_ref,
        )

        created_memory: Optional[MemoryRecord] = None
        superseded_memories: List[MemoryRecord] = []
        conflict_record: Optional[ConflictRecord] = None

        candidate_map: Dict[str, MemoryRecord] = {m.memory_id: m for m in candidates}
        target_memories = [
            candidate_map[mid] for mid in decision.conflicting_memory_ids if mid in candidate_map
        ]

        if decision.decision == DecisionType.ADD:
            created_memory = MemoryExtractionService.build_memory_record(
                fact=fact,
                workspace_id=workspace_id,
                source_id=src_id,
                source_reference=src_ref,
                extraction_method=extraction_method,
                status=MemoryStatus.ACTIVE,
                is_demo=is_demo,
            )
            await db.memories.insert_one(created_memory.model_dump())
            await self._insert_event(
                db=db,
                workspace_id=workspace_id,
                event_type=TimelineEventType.CREATED,
                memory_id=created_memory.memory_id,
                summary=f"Stored active memory: {created_memory.entity} {created_memory.relationship} {created_memory.value}",
                new_state=created_memory.model_dump(),
                source_type=created_memory.source_type,
                is_demo=is_demo,
            )

        elif decision.decision == DecisionType.COEXIST:
            # Avoid inserting an exact active duplicate if already stored
            if decision.conflict_type == "duplicate_fact" and target_memories:
                created_memory = None
            else:
                created_memory = MemoryExtractionService.build_memory_record(
                    fact=fact,
                    workspace_id=workspace_id,
                    source_id=src_id,
                    source_reference=src_ref,
                    extraction_method=extraction_method,
                    status=MemoryStatus.ACTIVE,
                    is_demo=is_demo,
                )
                await db.memories.insert_one(created_memory.model_dump())
                await self._insert_event(
                    db=db,
                    workspace_id=workspace_id,
                    event_type=TimelineEventType.COEXISTED,
                    memory_id=created_memory.memory_id,
                    related_memory_ids=[m.memory_id for m in candidates[:3]],
                    summary=f"Coexisting memory added: {created_memory.entity} {created_memory.attribute} = {created_memory.value}",
                    new_state=created_memory.model_dump(),
                    source_type=created_memory.source_type,
                    is_demo=is_demo,
                )

        elif decision.decision == DecisionType.UPDATE:
            now = utc_now_iso()
            supersedes_id = target_memories[0].memory_id if target_memories else None
            created_memory = MemoryExtractionService.build_memory_record(
                fact=fact,
                workspace_id=workspace_id,
                source_id=src_id,
                source_reference=src_ref,
                extraction_method=extraction_method,
                status=MemoryStatus.ACTIVE,
                supersedes=supersedes_id,
                is_demo=is_demo,
            )
            await db.memories.insert_one(created_memory.model_dump())

            for old in target_memories:
                old_snapshot = old.model_dump()
                # Set valid_to ONLY when transition date is explicitly known (never invent a date!)
                computed_valid_to = old.valid_to or fact.valid_from
                update_fields = {
                    "status": MemoryStatus.HISTORICAL.value,
                    "superseded_by": created_memory.memory_id,
                    "updated_at": now,
                    "pending_conflict_id": None,
                }
                if computed_valid_to is not None:
                    update_fields["valid_to"] = computed_valid_to

                await db.memories.update_one(
                    {"memory_id": old.memory_id},
                    {"$set": update_fields},
                )
                updated_old = old.model_copy(
                    update={
                        **update_fields,
                        "status": MemoryStatus.HISTORICAL,
                    }
                )
                superseded_memories.append(updated_old)

                await self._insert_event(
                    db=db,
                    workspace_id=workspace_id,
                    event_type=TimelineEventType.SUPERSEDED,
                    memory_id=old.memory_id,
                    related_memory_ids=[created_memory.memory_id],
                    summary=(
                        f"Superseded {old.entity} {old.attribute}='{old.value}' "
                        f"with '{created_memory.value}'"
                    ),
                    old_state=old_snapshot,
                    new_state=updated_old.model_dump(),
                    source_type=fact.source_type,
                    is_demo=is_demo,
                )

            await self._insert_event(
                db=db,
                workspace_id=workspace_id,
                event_type=TimelineEventType.UPDATED,
                memory_id=created_memory.memory_id,
                related_memory_ids=[m.memory_id for m in superseded_memories],
                summary=f"Updated {created_memory.entity} {created_memory.attribute} to '{created_memory.value}'",
                new_state=created_memory.model_dump(),
                source_type=created_memory.source_type,
                is_demo=is_demo,
            )

            # Also log an auto-resolved conflict record for analytics traceability
            conflict_record = ConflictRecord(
                conflict_id=f"cfl_{uuid.uuid4().hex[:12]}",
                workspace_id=workspace_id,
                new_fact=fact,
                source_id=src_id,
                source_reference=src_ref,
                existing_memory_ids=[m.memory_id for m in target_memories],
                existing_memories=target_memories,
                conflict_type=decision.conflict_type,
                decision=DecisionType.UPDATE,
                recommended_action="Supersede prior memory with new active memory",
                reason=decision.reason,
                evidence=decision.evidence,
                confidence=decision.confidence,
                requires_confirmation=False,
                resolution_status=ResolutionStatus.AUTO_RESOLVED,
                resulting_memory_id=created_memory.memory_id,
                resolved_at=now,
                is_demo=is_demo,
            )
            await db.conflicts.insert_one(conflict_record.model_dump())

        elif decision.decision == DecisionType.REJECT:
            now = utc_now_iso()
            conflict_record = ConflictRecord(
                conflict_id=f"cfl_{uuid.uuid4().hex[:12]}",
                workspace_id=workspace_id,
                new_fact=fact,
                source_id=src_id,
                source_reference=src_ref,
                existing_memory_ids=[m.memory_id for m in target_memories],
                existing_memories=target_memories,
                conflict_type=decision.conflict_type,
                decision=DecisionType.REJECT,
                recommended_action="Reject unreliable incoming fact",
                reason=decision.reason,
                evidence=decision.evidence,
                confidence=decision.confidence,
                requires_confirmation=False,
                resolution_status=ResolutionStatus.REJECTED,
                resolved_at=now,
                is_demo=is_demo,
            )
            await db.conflicts.insert_one(conflict_record.model_dump())
            await self._insert_event(
                db=db,
                workspace_id=workspace_id,
                event_type=TimelineEventType.REJECTED,
                related_memory_ids=[m.memory_id for m in target_memories],
                conflict_id=conflict_record.conflict_id,
                summary=f"Rejected incoming fact: {fact.entity} {fact.attribute} = {fact.value}",
                new_state=fact.model_dump(),
                source_type=fact.source_type,
                is_demo=is_demo,
            )

        elif decision.decision == DecisionType.NEEDS_CONFIRMATION:
            now = utc_now_iso()
            conflict_id = f"cfl_{uuid.uuid4().hex[:12]}"
            recommended = (
                "Retract or mark existing memory historical"
                if fact.is_negation
                else "Update existing memory and mark prior value historical"
            )
            conflict_record = ConflictRecord(
                conflict_id=conflict_id,
                workspace_id=workspace_id,
                new_fact=fact,
                source_id=src_id,
                source_reference=src_ref,
                existing_memory_ids=[m.memory_id for m in target_memories],
                existing_memories=target_memories,
                conflict_type=decision.conflict_type,
                decision=DecisionType.NEEDS_CONFIRMATION,
                recommended_action=recommended,
                reason=decision.reason,
                evidence=decision.evidence,
                confidence=decision.confidence,
                requires_confirmation=True,
                resolution_status=ResolutionStatus.PENDING,
                is_demo=is_demo,
            )
            await db.conflicts.insert_one(conflict_record.model_dump())

            # Mark existing target memories as disputed while awaiting user confirmation
            for target in target_memories:
                await db.memories.update_one(
                    {"memory_id": target.memory_id},
                    {
                        "$set": {
                            "status": MemoryStatus.DISPUTED.value,
                            "pending_conflict_id": conflict_id,
                            "updated_at": now,
                        }
                    },
                )

            await self._insert_event(
                db=db,
                workspace_id=workspace_id,
                event_type=TimelineEventType.CONFLICT_DETECTED,
                memory_id=target_memories[0].memory_id if target_memories else None,
                related_memory_ids=[m.memory_id for m in target_memories],
                conflict_id=conflict_id,
                summary=(
                    f"Conflict detected on {fact.entity}.{fact.attribute}: "
                    f"'{fact.value}' requires confirmation"
                ),
                old_state=target_memories[0].model_dump() if target_memories else None,
                new_state=fact.model_dump(),
                source_type=fact.source_type,
                is_demo=is_demo,
            )

        return FactProcessResult(
            fact=fact,
            decision=decision.decision,
            reason=decision.reason,
            evidence=decision.evidence,
            confidence=decision.confidence,
            conflict_type=decision.conflict_type,
            requires_confirmation=decision.requires_confirmation,
            created_memory=created_memory,
            superseded_memories=superseded_memories,
            related_memories=candidates,
            conflict_record=conflict_record,
        )

    async def resolve_conflict(
        self,
        db: AsyncIOMotorDatabase,
        conflict_id: str,
        action: str,
        note: Optional[str] = None,
    ) -> Tuple[ConflictRecord, Optional[MemoryRecord], List[MemoryRecord]]:
        """Apply user resolution ('approve_update', 'approve_coexist', 'reject') safely."""
        doc = await db.conflicts.find_one({"conflict_id": conflict_id}, {"_id": 0})
        if not doc:
            raise ValueError(f"Conflict '{conflict_id}' not found.")

        conflict = ConflictRecord.model_validate(doc)
        if conflict.resolution_status != ResolutionStatus.PENDING:
            raise ValueError(f"Conflict '{conflict_id}' is already {conflict.resolution_status.value}.")

        now = utc_now_iso()
        created_memory: Optional[MemoryRecord] = None
        updated_memories: List[MemoryRecord] = []

        target_cursor = db.memories.find(
            {"memory_id": {"$in": conflict.existing_memory_ids}},
            {"_id": 0},
        )
        target_docs = await target_cursor.to_list(length=50)
        targets = [MemoryRecord.model_validate(d) for d in target_docs]

        if action == "approve_update":
            if conflict.new_fact.is_negation:
                # Negation confirmed: mark existing memories historical/retracted without creating negated active fact
                for target in targets:
                    old_snap = target.model_dump()
                    upd = {
                        "status": MemoryStatus.HISTORICAL.value,
                        "pending_conflict_id": None,
                        "updated_at": now,
                    }
                    if conflict.new_fact.valid_from:
                        upd["valid_to"] = conflict.new_fact.valid_from
                    await db.memories.update_one({"memory_id": target.memory_id}, {"$set": upd})
                    updated = target.model_copy(update={**upd, "status": MemoryStatus.HISTORICAL})
                    updated_memories.append(updated)
                    await self._insert_event(
                        db=db,
                        workspace_id=conflict.workspace_id,
                        event_type=TimelineEventType.CONFIRMED,
                        memory_id=target.memory_id,
                        conflict_id=conflict.conflict_id,
                        summary=f"Confirmed retraction of {target.entity} {target.attribute}='{target.value}'",
                        old_state=old_snap,
                        new_state=updated.model_dump(),
                        source_type=conflict.new_fact.source_type,
                        is_demo=conflict.is_demo,
                    )
            else:
                supersedes_id = targets[0].memory_id if targets else None
                created_memory = MemoryExtractionService.build_memory_record(
                    fact=conflict.new_fact,
                    workspace_id=conflict.workspace_id,
                    source_id=conflict.source_id,
                    source_reference=conflict.source_reference,
                    extraction_method="user_confirmed",
                    status=MemoryStatus.ACTIVE,
                    supersedes=supersedes_id,
                    is_demo=conflict.is_demo,
                )
                await db.memories.insert_one(created_memory.model_dump())

                for target in targets:
                    old_snap = target.model_dump()
                    upd = {
                        "status": MemoryStatus.HISTORICAL.value,
                        "superseded_by": created_memory.memory_id,
                        "pending_conflict_id": None,
                        "updated_at": now,
                    }
                    if conflict.new_fact.valid_from and not target.valid_to:
                        upd["valid_to"] = conflict.new_fact.valid_from
                    await db.memories.update_one({"memory_id": target.memory_id}, {"$set": upd})
                    updated = target.model_copy(update={**upd, "status": MemoryStatus.HISTORICAL})
                    updated_memories.append(updated)

                    await self._insert_event(
                        db=db,
                        workspace_id=conflict.workspace_id,
                        event_type=TimelineEventType.SUPERSEDED,
                        memory_id=target.memory_id,
                        related_memory_ids=[created_memory.memory_id],
                        conflict_id=conflict.conflict_id,
                        summary=(
                            f"Confirmed update: '{target.value}' superseded by '{created_memory.value}'"
                        ),
                        old_state=old_snap,
                        new_state=updated.model_dump(),
                        source_type=conflict.new_fact.source_type,
                        is_demo=conflict.is_demo,
                    )

                await self._insert_event(
                    db=db,
                    workspace_id=conflict.workspace_id,
                    event_type=TimelineEventType.CONFIRMED,
                    memory_id=created_memory.memory_id,
                    related_memory_ids=[t.memory_id for t in targets],
                    conflict_id=conflict.conflict_id,
                    summary=f"User confirmed new memory: {created_memory.entity} {created_memory.attribute} = {created_memory.value}",
                    new_state=created_memory.model_dump(),
                    source_type=created_memory.source_type,
                    is_demo=conflict.is_demo,
                )

            new_res_status = ResolutionStatus.APPROVED

        elif action == "approve_coexist":
            created_memory = MemoryExtractionService.build_memory_record(
                fact=conflict.new_fact,
                workspace_id=conflict.workspace_id,
                source_id=conflict.source_id,
                source_reference=conflict.source_reference,
                extraction_method="user_confirmed",
                status=MemoryStatus.ACTIVE,
                is_demo=conflict.is_demo,
            )
            await db.memories.insert_one(created_memory.model_dump())

            for target in targets:
                upd = {
                    "status": MemoryStatus.ACTIVE.value,
                    "pending_conflict_id": None,
                    "updated_at": now,
                }
                await db.memories.update_one({"memory_id": target.memory_id}, {"$set": upd})
                updated_memories.append(
                    target.model_copy(update={**upd, "status": MemoryStatus.ACTIVE})
                )

            await self._insert_event(
                db=db,
                workspace_id=conflict.workspace_id,
                event_type=TimelineEventType.COEXISTED,
                memory_id=created_memory.memory_id,
                related_memory_ids=[t.memory_id for t in targets],
                conflict_id=conflict.conflict_id,
                summary=f"User allowed coexistence: '{created_memory.value}' alongside existing memories",
                new_state=created_memory.model_dump(),
                source_type=created_memory.source_type,
                is_demo=conflict.is_demo,
            )
            new_res_status = ResolutionStatus.APPROVED

        else:  # reject
            for target in targets:
                upd = {
                    "status": MemoryStatus.ACTIVE.value,
                    "pending_conflict_id": None,
                    "updated_at": now,
                }
                await db.memories.update_one({"memory_id": target.memory_id}, {"$set": upd})
                updated_memories.append(
                    target.model_copy(update={**upd, "status": MemoryStatus.ACTIVE})
                )

            await self._insert_event(
                db=db,
                workspace_id=conflict.workspace_id,
                event_type=TimelineEventType.REJECTED,
                related_memory_ids=[t.memory_id for t in targets],
                conflict_id=conflict.conflict_id,
                summary=(
                    f"User rejected proposed change '{conflict.new_fact.value}'; "
                    "retained existing active memory"
                ),
                new_state=conflict.new_fact.model_dump(),
                source_type=conflict.new_fact.source_type,
                is_demo=conflict.is_demo,
            )
            new_res_status = ResolutionStatus.REJECTED

        conflict_updates = {
            "resolution_status": new_res_status.value,
            "resolved_at": now,
            "resolution_note": note,
            "resulting_memory_id": created_memory.memory_id if created_memory else None,
        }
        await db.conflicts.update_one({"conflict_id": conflict_id}, {"$set": conflict_updates})
        resolved_conflict = conflict.model_copy(
            update={**conflict_updates, "resolution_status": new_res_status}
        )
        return resolved_conflict, created_memory, updated_memories

    async def _insert_event(
        self,
        db: AsyncIOMotorDatabase,
        workspace_id: str,
        event_type: TimelineEventType,
        summary: str,
        source_type: str,
        memory_id: Optional[str] = None,
        related_memory_ids: Optional[List[str]] = None,
        conflict_id: Optional[str] = None,
        old_state: Optional[dict] = None,
        new_state: Optional[dict] = None,
        is_demo: bool = False,
    ) -> None:
        event = TimelineEvent(
            event_id=f"evt_{uuid.uuid4().hex[:12]}",
            workspace_id=workspace_id,
            event_type=event_type,
            memory_id=memory_id,
            related_memory_ids=related_memory_ids or [],
            conflict_id=conflict_id,
            summary=summary,
            old_state=old_state,
            new_state=new_state,
            source_type=source_type,
            is_demo=is_demo,
        )
        await db.timeline_events.insert_one(event.model_dump())


conflict_service = ConflictResolutionService()
