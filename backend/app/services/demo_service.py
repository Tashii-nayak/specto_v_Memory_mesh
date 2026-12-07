"""Reproducible Demonstration Mode runner executing real conflict & retrieval workflows."""

from __future__ import annotations

import uuid
from typing import Any, Dict, List

from motor.motor_asyncio import AsyncIOMotorDatabase

from app.models.memory import (
    EntityType,
    ExtractedFact,
    StatementType,
    utc_now_iso,
)
from app.services.conflict_service import conflict_service
from app.services.embedding_service import embedding_service
from app.services.retrieval_service import retrieval_service
from app.workflows.memory_workflow import MemoryLangGraphWorkflow

DEMO_WORKSPACE_ID = "demo"


class DemoService:
    """Seeds and executes the reproducible MemoryMesh demonstration scenario."""

    async def reset_demo_workspace(self, db: AsyncIOMotorDatabase) -> None:
        """Clear all records inside the isolated demo workspace."""
        for coll in (db.memories, db.conflicts, db.timeline_events, db.chat_messages):
            await coll.delete_many({"workspace_id": DEMO_WORKSPACE_ID})

    async def load_reproducible_demo(self, db: AsyncIOMotorDatabase) -> Dict[str, Any]:
        """Run the full 10-step demonstration + coexistence + confirmation scenarios."""
        await self.reset_demo_workspace(db)
        steps_log: List[Dict[str, Any]] = []

        # Step 1-2: User works at Google (Jan 2026)
        fact_google = ExtractedFact(
            entity="User",
            entity_type=EntityType.USER,
            attribute="employer",
            value="Google",
            target_type=EntityType.ORGANIZATION,
            relationship="works_at",
            context="employment",
            valid_from="2026-01-01",
            source_type="demo_script",
            statement_type=StatementType.EXPLICIT,
            confidence=0.98,
            raw_excerpt="I joined Google in January 2026 as a software engineer.",
        )
        res1 = await conflict_service.process_fact(
            db=db,
            fact=fact_google,
            workspace_id=DEMO_WORKSPACE_ID,
            source_reference="I joined Google in January 2026 as a software engineer.",
            extraction_method="demo",
            source_text="I joined Google in January 2026 as a software engineer.",
        )
        steps_log.append(
            {
                "step": 1,
                "label": "Store initial employment at Google",
                "decision": res1.decision.value,
                "memory_id": res1.created_memory.memory_id if res1.created_memory else None,
            }
        )

        # Step 3-6: User leaves Google and joins Microsoft (April 2026) -> UPDATE
        fact_microsoft = ExtractedFact(
            entity="User",
            entity_type=EntityType.USER,
            attribute="employer",
            value="Microsoft",
            target_type=EntityType.ORGANIZATION,
            relationship="works_at",
            context="employment",
            valid_from="2026-04-01",
            source_type="demo_script",
            statement_type=StatementType.EXPLICIT,
            confidence=0.98,
            transition_cue=True,
            replaces_value="Google",
            raw_excerpt="I left Google and joined Microsoft in April 2026.",
        )
        res2 = await conflict_service.process_fact(
            db=db,
            fact=fact_microsoft,
            workspace_id=DEMO_WORKSPACE_ID,
            source_reference="I left Google and joined Microsoft in April 2026.",
            extraction_method="demo",
            source_text="I left Google and joined Microsoft in April 2026.",
        )
        steps_log.append(
            {
                "step": 2,
                "label": "Detect transition to Microsoft (Google -> historical, Microsoft -> active)",
                "decision": res2.decision.value,
                "memory_id": res2.created_memory.memory_id if res2.created_memory else None,
                "superseded_ids": [m.memory_id for m in res2.superseded_memories],
            }
        )

        # Coexistence Scenario: Residence in Ranchi + Work location in Delhi + Skills Python & Java
        coexist_facts = [
            (
                "User lives in Ranchi.",
                ExtractedFact(
                    entity="User",
                    entity_type=EntityType.USER,
                    attribute="residence",
                    value="Ranchi",
                    target_type=EntityType.LOCATION,
                    relationship="lives_in",
                    context="residence",
                    source_type="demo_script",
                    statement_type=StatementType.EXPLICIT,
                    confidence=0.95,
                    raw_excerpt="I live in Ranchi.",
                ),
            ),
            (
                "User works in Delhi.",
                ExtractedFact(
                    entity="User",
                    entity_type=EntityType.USER,
                    attribute="work_location",
                    value="Delhi",
                    target_type=EntityType.LOCATION,
                    relationship="works_at",
                    context="work_location",
                    source_type="demo_script",
                    statement_type=StatementType.EXPLICIT,
                    confidence=0.94,
                    raw_excerpt="I currently work in Delhi.",
                ),
            ),
            (
                "User likes Python.",
                ExtractedFact(
                    entity="User",
                    entity_type=EntityType.USER,
                    attribute="likes",
                    value="Python",
                    target_type=EntityType.SKILL,
                    relationship="likes",
                    context="preference",
                    source_type="demo_script",
                    statement_type=StatementType.EXPLICIT,
                    confidence=0.96,
                    raw_excerpt="I like Python.",
                ),
            ),
            (
                "User likes Java.",
                ExtractedFact(
                    entity="User",
                    entity_type=EntityType.USER,
                    attribute="likes",
                    value="Java",
                    target_type=EntityType.SKILL,
                    relationship="likes",
                    context="preference",
                    source_type="demo_script",
                    statement_type=StatementType.EXPLICIT,
                    confidence=0.93,
                    raw_excerpt="I also like Java.",
                ),
            ),
        ]
        for msg, f in coexist_facts:
            r = await conflict_service.process_fact(
                db=db,
                fact=f,
                workspace_id=DEMO_WORKSPACE_ID,
                source_reference=msg,
                extraction_method="demo",
                source_text=msg,
            )
            steps_log.append(
                {
                    "step": len(steps_log) + 1,
                    "label": msg,
                    "decision": r.decision.value,
                    "memory_id": r.created_memory.memory_id if r.created_memory else None,
                }
            )

        # Inferred memory example (visualized distinctly as inferred)
        inferred_fact = ExtractedFact(
            entity="User",
            entity_type=EntityType.USER,
            attribute="skill",
            value="Distributed Systems",
            target_type=EntityType.SKILL,
            relationship="uses",
            context="engineering",
            source_type="ai_inference",
            statement_type=StatementType.INFERRED,
            confidence=0.72,
            raw_excerpt="Inferred from enterprise software engineering roles.",
        )
        res_inf = await conflict_service.process_fact(
            db=db,
            fact=inferred_fact,
            workspace_id=DEMO_WORKSPACE_ID,
            source_reference="Inferred from career history",
            extraction_method="demo",
            source_text="Inferred skill: Distributed Systems",
        )
        steps_log.append(
            {
                "step": len(steps_log) + 1,
                "label": "Store inferred skill (Distributed Systems)",
                "decision": res_inf.decision.value,
                "memory_id": res_inf.created_memory.memory_id if res_inf.created_memory else None,
            }
        )

        # Pending confirmation example: Server A Python 3.10 vs Python 3.12
        srv_old = ExtractedFact(
            entity="Server A",
            entity_type=EntityType.SERVER,
            attribute="python_version",
            value="Python 3.10",
            target_type=EntityType.TECHNOLOGY,
            relationship="uses",
            context="infrastructure",
            source_type="system_config",
            statement_type=StatementType.EXPLICIT,
            confidence=0.97,
            raw_excerpt="Server A uses Python 3.10.",
        )
        await conflict_service.process_fact(
            db=db,
            fact=srv_old,
            workspace_id=DEMO_WORKSPACE_ID,
            source_reference="Server A uses Python 3.10.",
            extraction_method="demo",
            source_text="Server A uses Python 3.10.",
        )
        srv_new = ExtractedFact(
            entity="Server A",
            entity_type=EntityType.SERVER,
            attribute="python_version",
            value="Python 3.12",
            target_type=EntityType.TECHNOLOGY,
            relationship="uses",
            context="infrastructure",
            source_type="user_message",
            statement_type=StatementType.EXPLICIT,
            confidence=0.92,
            raw_excerpt="Server A uses Python 3.12.",
        )
        res_cfl = await conflict_service.process_fact(
            db=db,
            fact=srv_new,
            workspace_id=DEMO_WORKSPACE_ID,
            source_reference="Server A uses Python 3.12.",
            extraction_method="demo",
            source_text="Server A uses Python 3.12.",
        )
        steps_log.append(
            {
                "step": len(steps_log) + 1,
                "label": "Detect Server A Python version conflict (3.10 vs 3.12)",
                "decision": res_cfl.decision.value,
                "conflict_id": res_cfl.conflict_record.conflict_id if res_cfl.conflict_record else None,
            }
        )

        # Steps 7-10: Execute temporal retrieval queries & save sample chat transcript
        q_present = "Where do I currently work?"
        _, present_mems = await retrieval_service.retrieve_for_query(
            db, workspace_id=DEMO_WORKSPACE_ID, query=q_present
        )
        ans_present = MemoryLangGraphWorkflow._build_deterministic_grounded_response(
            user_message=q_present,
            temporal_focus="present",
            supporting=present_mems,
            results=[],
            pending=[],
        )

        q_past = "Where did I previously work?"
        _, past_mems = await retrieval_service.retrieve_for_query(
            db, workspace_id=DEMO_WORKSPACE_ID, query=q_past
        )
        ans_past = MemoryLangGraphWorkflow._build_deterministic_grounded_response(
            user_message=q_past,
            temporal_focus="past",
            supporting=past_mems,
            results=[],
            pending=[],
        )

        # Persist conversation turns in demo chat history
        demo_turns = [
            ("user", "I joined Google in January 2026 as a software engineer.", []),
            ("assistant", f"Stored initial employment at Google [{res1.created_memory.memory_id if res1.created_memory else ''}].", [res1.created_memory.memory_id] if res1.created_memory else []),
            ("user", "I left Google and joined Microsoft in April 2026.", []),
            ("assistant", f"Detected career transition: marked Google as historical and set Microsoft as your active employer [{res2.created_memory.memory_id if res2.created_memory else ''}].", [res2.created_memory.memory_id] if res2.created_memory else []),
            ("user", q_present, []),
            ("assistant", ans_present, [m.memory_id for m in present_mems[:2]]),
            ("user", q_past, []),
            ("assistant", ans_past, [m.memory_id for m in past_mems[:2]]),
        ]
        for role, content, mem_ids in demo_turns:
            await db.chat_messages.insert_one(
                {
                    "message_id": f"msg_{uuid.uuid4().hex[:12]}",
                    "workspace_id": DEMO_WORKSPACE_ID,
                    "role": role,
                    "content": content,
                    "extracted_facts": [],
                    "decisions": [],
                    "supporting_memory_ids": mem_ids,
                    "pending_conflict_ids": [],
                    "workflow_trace": [],
                    "created_at": utc_now_iso(),
                    "is_demo": True,
                }
            )

        await embedding_service.sync_workspace(db, DEMO_WORKSPACE_ID)

        return {
            "workspace_id": DEMO_WORKSPACE_ID,
            "is_demo": True,
            "steps": steps_log,
            "verification_queries": [
                {"question": q_present, "answer": ans_present},
                {"question": q_past, "answer": ans_past},
            ],
        }


demo_service = DemoService()
