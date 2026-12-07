"""Gemini-based intelligent memory extraction service."""

from __future__ import annotations

import logging
import uuid
from typing import List, Optional

from motor.motor_asyncio import AsyncIOMotorDatabase
from pydantic import BaseModel, Field

from app.models.memory import (
    ExtractedFact,
    MemoryRecord,
    MemoryStatus,
    StatementType,
    TimelineEvent,
    TimelineEventType,
    utc_now_iso,
)
from app.services.gemini_client import GeminiClient, gemini_client

logger = logging.getLogger(__name__)


class ExtractionPayload(BaseModel):
    """Envelope schema returned by Gemini fact extraction."""

    facts: List[ExtractedFact] = Field(default_factory=list)
    is_question_only: bool = Field(
        default=False,
        description="True if the message only asks a question and asserts no new personal or system facts",
    )


EXTRACTION_SYSTEM_PROMPT = """You are MemoryMesh's structured memory extraction engine.
Your job is to extract atomic, factual, long-term memory statements from a user's message.

Rules:
1. Extract EVERY distinct fact in the message as a separate item in `facts`.
2. If the message is purely a question (e.g., "Where do I currently work?") and asserts no new facts, return `facts: []` and `is_question_only: true`.
3. Normalize fields carefully:
   - `entity`: e.g. "User" for first-person statements ("I", "my"), or named entity like "Server A", "Project Atlas".
   - `entity_type`: one of User, Organization, Location, Skill, Technology, Server, Event, Other.
   - `attribute`: concise snake_case attribute, e.g. "employer", "role", "location", "residence", "work_location", "python_version", "programming_language", "skill", "education".
   - `value`: clean canonical value, e.g. "Google", "Software Engineer", "Delhi", "Python 3.12".
   - `target_type`: Organization, Location, Skill, Technology, Server, Event, or Other.
   - `relationship`: concise snake_case edge label, e.g. "works_at", "lives_in", "studied_at", "uses", "likes", "has_role", "located_in", "related_to".
   - `context`: concise domain context, e.g. "employment", "residence", "work_location", "preference", "infrastructure", "education".
4. Temporal accuracy (CRITICAL):
   - Extract `valid_from` or `valid_to` ONLY when a date/month/year is explicitly stated in the message (format ISO YYYY-MM-DD, e.g., "January 2026" -> "2026-01-01", "April 2026" -> "2026-04-01").
   - NEVER invent or guess dates. If no date is stated, set `valid_from` and `valid_to` to null.
5. Distinguish `statement_type`:
   - "explicit": directly stated by the user.
   - "inferred": reasonably implied by context (set lower confidence <= 0.75).
6. Transition & negation flags:
   - Set `transition_cue: true` and `replaces_value` when the user explicitly indicates leaving/replacing something (e.g., "I left Google and joined Microsoft", "migrated Server A from Python 3.10 to 3.12").
   - Do NOT extract the already-ended old entity as a new active employer unless recording a transition; extract the new fact with `transition_cue: true` and `replaces_value: "Google"`. If the user explicitly introduces a past fact for the first time (e.g., "I previously worked at Infosys in 2022"), extract it with `valid_from`/`valid_to`.
   - Set `is_negation: true` when the message explicitly denies or negates a fact (e.g., "I never worked at Google").
7. Output valid JSON matching the schema."""


class MemoryExtractionService:
    """Extracts structured facts via Gemini and persists initial memories."""

    def __init__(self, client: Optional[GeminiClient] = None) -> None:
        self.client = client or gemini_client

    async def extract_facts(
        self,
        message: str,
        source_type: str = "user_message",
    ) -> ExtractionPayload:
        """Extract validated structured facts from text using Gemini API."""
        prompt = (
            f"Source type: {source_type}\n"
            f"Message:\n\"\"\"{message}\"\"\"\n\n"
            "Extract all factual memory assertions following the rules."
        )
        payload = await self.client.generate_json(
            prompt=prompt,
            schema=ExtractionPayload,
            system_instruction=EXTRACTION_SYSTEM_PROMPT,
            temperature=0.05,
        )
        # Ensure source_type propagates cleanly onto each extracted fact.
        for fact in payload.facts:
            fact.source_type = source_type
            if fact.statement_type == StatementType.INFERRED and fact.confidence > 0.8:
                fact.confidence = 0.75
        return payload

    @staticmethod
    def build_memory_record(
        fact: ExtractedFact,
        workspace_id: str,
        source_id: str,
        source_reference: str,
        extraction_method: str = "gemini",
        status: MemoryStatus = MemoryStatus.ACTIVE,
        supersedes: Optional[str] = None,
        is_demo: bool = False,
    ) -> MemoryRecord:
        """Construct a full MemoryRecord with provenance and temporal fields."""
        now = utc_now_iso()
        return MemoryRecord(
            memory_id=f"mem_{uuid.uuid4().hex[:12]}",
            workspace_id=workspace_id,
            entity=fact.entity.strip(),
            entity_type=fact.entity_type.value,
            attribute=fact.attribute,
            value=fact.value.strip(),
            target_type=fact.target_type.value,
            relationship=fact.relationship,
            context=fact.context,
            status=status,
            valid_from=fact.valid_from,
            valid_to=fact.valid_to,
            recorded_at=now,
            updated_at=now,
            source_id=source_id,
            source_type=fact.source_type,
            source_reference=source_reference,
            extraction_method=extraction_method,
            statement_type=fact.statement_type,
            confidence=fact.confidence,
            supersedes=supersedes,
            is_demo=is_demo,
        )

    async def extract_and_save(
        self,
        db: AsyncIOMotorDatabase,
        message: str,
        workspace_id: str = "default",
        source_type: str = "user_message",
        source_reference: Optional[str] = None,
        save_to_db: bool = True,
    ) -> tuple[ExtractionPayload, List[MemoryRecord]]:
        """Extract facts with Gemini and optionally persist directly to MongoDB."""
        payload = await self.extract_facts(message=message, source_type=source_type)
        saved: List[MemoryRecord] = []
        if not save_to_db or not payload.facts:
            return payload, saved

        source_id = f"src_{uuid.uuid4().hex[:10]}"
        ref = source_reference or message
        is_demo = workspace_id == "demo"

        for fact in payload.facts:
            record = self.build_memory_record(
                fact=fact,
                workspace_id=workspace_id,
                source_id=source_id,
                source_reference=ref,
                extraction_method="gemini",
                status=MemoryStatus.ACTIVE,
                is_demo=is_demo,
            )
            await db.memories.insert_one(record.model_dump())
            event = TimelineEvent(
                event_id=f"evt_{uuid.uuid4().hex[:12]}",
                workspace_id=workspace_id,
                event_type=TimelineEventType.CREATED,
                memory_id=record.memory_id,
                summary=f"Extracted memory: {record.entity} {record.attribute} = {record.value}",
                new_state=record.model_dump(),
                source_type=record.source_type,
                is_demo=is_demo,
            )
            await db.timeline_events.insert_one(event.model_dump())
            saved.append(record)

        return payload, saved


extraction_service = MemoryExtractionService()
