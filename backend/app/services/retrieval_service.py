"""Hybrid retrieval combining metadata filtering, temporal tense, and FAISS similarity."""

from __future__ import annotations

import re
from typing import Dict, List, Optional, Tuple

from motor.motor_asyncio import AsyncIOMotorDatabase

from app.models.memory import ExtractedFact, MemoryRecord, MemoryStatus
from app.services.embedding_service import embedding_service

PAST_TENSE_PATTERNS = re.compile(
    r"\b(previously|used to|formerly|before|earlier|past|previous|old|prior|worked at|lived in|did i work|history)\b",
    re.IGNORECASE,
)
PRESENT_TENSE_PATTERNS = re.compile(
    r"\b(currently|now|present|today|right now|at the moment|where do i|what do i|who am i)\b",
    re.IGNORECASE,
)


def detect_temporal_focus(query: str) -> str:
    """Classify query temporal orientation: 'past', 'present', or 'all'."""
    if PAST_TENSE_PATTERNS.search(query):
        return "past"
    if PRESENT_TENSE_PATTERNS.search(query):
        return "present"
    return "present"


class RetrievalService:
    """Hybrid memory retriever over MongoDB metadata + FAISS semantic search."""

    async def retrieve_for_fact(
        self,
        db: AsyncIOMotorDatabase,
        workspace_id: str,
        fact: ExtractedFact,
        top_k: int = 8,
    ) -> List[MemoryRecord]:
        """Step 1 of conflict detection: entity/attribute metadata match first, then FAISS similarity."""
        seen: Dict[str, MemoryRecord] = {}

        # 1. Metadata match: exact entity (case-insensitive) + attribute or same entity
        entity_regex = {"$regex": f"^{re.escape(fact.entity.strip())}$", "$options": "i"}
        cursor = db.memories.find(
            {
                "workspace_id": workspace_id,
                "entity": entity_regex,
                "status": {"$ne": MemoryStatus.REJECTED.value},
            },
            {"_id": 0},
        )
        entity_docs = await cursor.to_list(length=100)
        for doc in entity_docs:
            rec = MemoryRecord.model_validate(doc)
            # Prioritize same attribute or same context or replaces_value match
            if (
                rec.attribute == fact.attribute
                or rec.context == fact.context
                or (fact.replaces_value and rec.value.lower() == fact.replaces_value.lower())
                or rec.value.lower() == fact.value.lower()
            ):
                seen[rec.memory_id] = rec

        # 2. Semantic similarity via FAISS (filtered so unrelated entities aren't conflated)
        query_text = f"{fact.entity} {fact.relationship.replace('_', ' ')} {fact.value} {fact.attribute} {fact.context}"
        hits = await embedding_service.search(db, workspace_id, query_text, top_k=top_k)
        candidate_ids = [mid for mid, score in hits if score >= 0.35 and mid not in seen]

        if candidate_ids:
            sem_cursor = db.memories.find(
                {
                    "workspace_id": workspace_id,
                    "memory_id": {"$in": candidate_ids},
                    "status": {"$ne": MemoryStatus.REJECTED.value},
                },
                {"_id": 0},
            )
            sem_docs = await sem_cursor.to_list(length=top_k)
            for doc in sem_docs:
                rec = MemoryRecord.model_validate(doc)
                seen[rec.memory_id] = rec

        # Sort active/disputed first, then historical
        status_rank = {
            MemoryStatus.ACTIVE: 0,
            MemoryStatus.DISPUTED: 1,
            MemoryStatus.HISTORICAL: 2,
            MemoryStatus.REJECTED: 3,
        }
        return sorted(seen.values(), key=lambda m: (status_rank.get(m.status, 9), m.recorded_at))

    async def retrieve_for_query(
        self,
        db: AsyncIOMotorDatabase,
        workspace_id: str,
        query: str,
        top_k: int = 8,
    ) -> Tuple[str, List[MemoryRecord]]:
        """Retrieve relevant memories for a chat question respecting temporal tense and status."""
        temporal_focus = detect_temporal_focus(query)

        # Fetch all non-rejected memories in workspace for metadata + keyword boosting
        all_cursor = db.memories.find(
            {
                "workspace_id": workspace_id,
                "status": {"$ne": MemoryStatus.REJECTED.value},
            },
            {"_id": 0},
        )
        all_docs = await all_cursor.to_list(length=1000)
        all_memories = {d["memory_id"]: MemoryRecord.model_validate(d) for d in all_docs}
        if not all_memories:
            return temporal_focus, []

        semantic_hits = await embedding_service.search(db, workspace_id, query, top_k=max(top_k * 2, 12))
        sim_scores: Dict[str, float] = {mid: score for mid, score in semantic_hits}

        query_lower = query.lower()
        query_terms = set(re.findall(r"[a-z0-9]+", query_lower))

        scored: List[Tuple[float, MemoryRecord]] = []
        for mid, rec in all_memories.items():
            # Temporal filtering / scoring
            if temporal_focus == "past" and rec.status != MemoryStatus.HISTORICAL:
                # Keep active only with lower score in case user asks "where did I work" with only historical or transition
                tense_bonus = -0.35
            elif temporal_focus == "past" and rec.status == MemoryStatus.HISTORICAL:
                tense_bonus = 0.65
            elif temporal_focus == "present" and rec.status == MemoryStatus.ACTIVE:
                tense_bonus = 0.55
            elif temporal_focus == "present" and rec.status == MemoryStatus.DISPUTED:
                tense_bonus = 0.30
            else:
                tense_bonus = -0.45

            sem = sim_scores.get(mid, 0.0)
            mem_text = f"{rec.entity} {rec.attribute} {rec.value} {rec.relationship} {rec.context}".lower()
            mem_terms = set(re.findall(r"[a-z0-9]+", mem_text))
            overlap = len(query_terms & mem_terms) * 0.12

            # Domain keyword boosts for common questions ("work", "live", "Python", etc.)
            if "work" in query_lower or "employer" in query_lower or "company" in query_lower:
                if rec.attribute in {"employer", "company", "organization"}:
                    overlap += 0.65
                elif rec.attribute in {"role", "job", "job_title"}:
                    overlap += 0.30
                elif rec.attribute == "work_location":
                    overlap += 0.25 if any(k in query_lower for k in ("city", "location", "office")) else 0.10
            if any(w in query_lower for w in ("live", "city", "location")) and rec.attribute in {
                "residence",
                "location",
                "city",
                "work_location",
            }:
                overlap += 0.45

            total_score = sem + tense_bonus + overlap
            scored.append((total_score, rec))

        scored.sort(key=lambda item: item[0], reverse=True)

        # If past-tense and historical records exist, surface historical ones clearly
        if temporal_focus == "past":
            historical_first = [r for _, r in scored if r.status == MemoryStatus.HISTORICAL]
            others = [r for _, r in scored if r.status != MemoryStatus.HISTORICAL]
            combined = (historical_first + others)[:top_k]
            return temporal_focus, combined

        # If present-tense, prefer active + disputed over historical unless none match
        active_or_disputed = [r for _, r in scored if r.status in {MemoryStatus.ACTIVE, MemoryStatus.DISPUTED}]
        if active_or_disputed:
            return temporal_focus, active_or_disputed[:top_k]
        return temporal_focus, [r for _, r in scored[:top_k]]


retrieval_service = RetrievalService()
