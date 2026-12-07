"""Comprehensive tests for extraction, conflict resolution, temporal reasoning, LangGraph, and API."""

from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import MagicMock

import httpx
import pytest
from google.genai import errors as genai_errors
from httpx import ASGITransport, AsyncClient

from app.db.mongodb import get_database
from app.main import app
from app.models.memory import (
    DecisionType,
    EntityType,
    ExtractedFact,
    MemoryStatus,
    ResolutionStatus,
    StatementType,
)
from app.services.analytics_service import analytics_service
from app.services.conflict_service import ConflictResolutionService
from app.services.demo_service import demo_service
from app.services.extraction_service import ExtractionPayload, MemoryExtractionService
from app.services.gemini_client import GeminiClient, GeminiNotConfiguredError, GeminiServiceError
from app.services.graph_service import graph_service
from app.services.retrieval_service import retrieval_service
from app.workflows.memory_workflow import MemoryLangGraphWorkflow


class StubGeminiClient(GeminiClient):
    """Deterministic stub simulating Gemini structured JSON output for 10+ scenarios."""

    SCENARIOS = {
        "I joined Google in January 2026 as a software engineer.": {
            "is_question_only": False,
            "facts": [
                {
                    "entity": "User",
                    "entity_type": "User",
                    "attribute": "employer",
                    "value": "Google",
                    "target_type": "Organization",
                    "relationship": "works_at",
                    "context": "employment",
                    "valid_from": "2026-01-01",
                    "valid_to": None,
                    "statement_type": "explicit",
                    "confidence": 0.98,
                },
                {
                    "entity": "User",
                    "entity_type": "User",
                    "attribute": "role",
                    "value": "Software Engineer",
                    "target_type": "Other",
                    "relationship": "has_role",
                    "context": "employment",
                    "valid_from": "2026-01-01",
                    "valid_to": None,
                    "statement_type": "explicit",
                    "confidence": 0.95,
                },
            ],
        },
        "I live in Ranchi and work in Delhi.": {
            "is_question_only": False,
            "facts": [
                {
                    "entity": "User",
                    "entity_type": "User",
                    "attribute": "residence",
                    "value": "Ranchi",
                    "target_type": "Location",
                    "relationship": "lives_in",
                    "context": "residence",
                    "valid_from": None,
                    "valid_to": None,
                    "statement_type": "explicit",
                    "confidence": 0.96,
                },
                {
                    "entity": "User",
                    "entity_type": "User",
                    "attribute": "work_location",
                    "value": "Delhi",
                    "target_type": "Location",
                    "relationship": "works_at",
                    "context": "work_location",
                    "valid_from": None,
                    "valid_to": None,
                    "statement_type": "explicit",
                    "confidence": 0.94,
                },
            ],
        },
        "I studied Computer Science at IIT Kharagpur from 2019 to 2023.": {
            "is_question_only": False,
            "facts": [
                {
                    "entity": "User",
                    "entity_type": "User",
                    "attribute": "studied_at",
                    "value": "IIT Kharagpur",
                    "target_type": "Organization",
                    "relationship": "studied_at",
                    "context": "education",
                    "valid_from": "2019-01-01",
                    "valid_to": "2023-12-31",
                    "statement_type": "explicit",
                    "confidence": 0.97,
                }
            ],
        },
        "I left Google and joined Microsoft in April 2026.": {
            "is_question_only": False,
            "facts": [
                {
                    "entity": "User",
                    "entity_type": "User",
                    "attribute": "employer",
                    "value": "Microsoft",
                    "target_type": "Organization",
                    "relationship": "works_at",
                    "context": "employment",
                    "valid_from": "2026-04-01",
                    "valid_to": None,
                    "statement_type": "explicit",
                    "confidence": 0.98,
                    "transition_cue": True,
                    "replaces_value": "Google",
                }
            ],
        },
        "Server A uses Python 3.10 in production.": {
            "is_question_only": False,
            "facts": [
                {
                    "entity": "Server A",
                    "entity_type": "Server",
                    "attribute": "python_version",
                    "value": "Python 3.10",
                    "target_type": "Technology",
                    "relationship": "uses",
                    "context": "infrastructure",
                    "valid_from": None,
                    "valid_to": None,
                    "statement_type": "explicit",
                    "confidence": 0.96,
                }
            ],
        },
        "Server A uses Python 3.12.": {
            "is_question_only": False,
            "facts": [
                {
                    "entity": "Server A",
                    "entity_type": "Server",
                    "attribute": "python_version",
                    "value": "Python 3.12",
                    "target_type": "Technology",
                    "relationship": "uses",
                    "context": "infrastructure",
                    "valid_from": None,
                    "valid_to": None,
                    "statement_type": "explicit",
                    "confidence": 0.93,
                }
            ],
        },
        "I enjoy building backend APIs with Python and FastAPI.": {
            "is_question_only": False,
            "facts": [
                {
                    "entity": "User",
                    "entity_type": "User",
                    "attribute": "likes",
                    "value": "Python",
                    "target_type": "Skill",
                    "relationship": "likes",
                    "context": "preference",
                    "statement_type": "explicit",
                    "confidence": 0.95,
                },
                {
                    "entity": "User",
                    "entity_type": "User",
                    "attribute": "likes",
                    "value": "FastAPI",
                    "target_type": "Technology",
                    "relationship": "likes",
                    "context": "preference",
                    "statement_type": "explicit",
                    "confidence": 0.94,
                },
            ],
        },
        "I also like Java for distributed systems.": {
            "is_question_only": False,
            "facts": [
                {
                    "entity": "User",
                    "entity_type": "User",
                    "attribute": "likes",
                    "value": "Java",
                    "target_type": "Skill",
                    "relationship": "likes",
                    "context": "preference",
                    "statement_type": "explicit",
                    "confidence": 0.93,
                }
            ],
        },
        "Since she manages Kubernetes clusters daily, she probably knows Docker.": {
            "is_question_only": False,
            "facts": [
                {
                    "entity": "User",
                    "entity_type": "User",
                    "attribute": "skill",
                    "value": "Docker",
                    "target_type": "Skill",
                    "relationship": "uses",
                    "context": "engineering",
                    "statement_type": "inferred",
                    "confidence": 0.72,
                }
            ],
        },
        "I never worked at Google.": {
            "is_question_only": False,
            "facts": [
                {
                    "entity": "User",
                    "entity_type": "User",
                    "attribute": "employer",
                    "value": "Google",
                    "target_type": "Organization",
                    "relationship": "works_at",
                    "context": "employment",
                    "statement_type": "explicit",
                    "confidence": 0.9,
                    "is_negation": True,
                }
            ],
        },
        "Where do I currently work?": {"is_question_only": True, "facts": []},
        "Where did I previously work?": {"is_question_only": True, "facts": []},
    }

    def __init__(self) -> None:
        super().__init__(api_key="stub-key", model="gemini-2.5-flash")

    @property
    def is_configured(self) -> bool:
        return True

    async def generate_json(self, prompt: str, schema, system_instruction=None, temperature=0.1):
        for text, payload in self.SCENARIOS.items():
            if text in prompt:
                return schema.model_validate(payload)
        return schema.model_validate({"is_question_only": True, "facts": []})

    async def generate_text(self, prompt: str, system_instruction=None, temperature=0.3) -> str:
        return ""


@pytest.mark.asyncio
async def test_extraction_10_scenarios_and_missing_dates(test_db):
    """Test extraction service across 10 diverse messages, multi-facts, dates, and inferred flags."""
    extractor = MemoryExtractionService(client=StubGeminiClient())

    messages = [
        "I joined Google in January 2026 as a software engineer.",
        "I live in Ranchi and work in Delhi.",
        "I studied Computer Science at IIT Kharagpur from 2019 to 2023.",
        "I left Google and joined Microsoft in April 2026.",
        "Server A uses Python 3.10 in production.",
        "Server A uses Python 3.12.",
        "I enjoy building backend APIs with Python and FastAPI.",
        "I also like Java for distributed systems.",
        "Since she manages Kubernetes clusters daily, she probably knows Docker.",
        "I never worked at Google.",
    ]

    total_facts = 0
    for msg in messages:
        payload, saved = await extractor.extract_and_save(
            db=test_db, message=msg, workspace_id="extract_test", save_to_db=True
        )
        assert len(payload.facts) >= 1
        assert len(saved) == len(payload.facts)
        total_facts += len(saved)

    assert total_facts == 13

    # Verify missing dates were NOT invented
    ranchi_doc = await test_db.memories.find_one(
        {"workspace_id": "extract_test", "value": "Ranchi"}, {"_id": 0}
    )
    assert ranchi_doc is not None
    assert ranchi_doc["valid_from"] is None
    assert ranchi_doc["valid_to"] is None

    # Verify explicit vs inferred distinction
    docker_doc = await test_db.memories.find_one(
        {"workspace_id": "extract_test", "value": "Docker"}, {"_id": 0}
    )
    assert docker_doc["statement_type"] == "inferred"
    assert docker_doc["confidence"] <= 0.75


@pytest.mark.asyncio
async def test_gemini_error_and_malformed_json_handling():
    """Verify graceful failures for unconfigured keys, upstream errors, timeouts, and malformed JSON."""
    for placeholder in ("", "your_gemini_api_key_here", "<YOUR_KEY>"):
        unconfigured = GeminiClient(api_key=placeholder)
        assert not unconfigured.is_configured
        with pytest.raises(GeminiNotConfiguredError):
            await unconfigured.generate_json("hello", ExtractionPayload)

    secret_key = "AIzaSyTestSecretKeyValue123456"
    client = GeminiClient(api_key=secret_key, timeout_seconds=5.0)
    mock_sdk = MagicMock()
    mock_sdk.models.generate_content.return_value = SimpleNamespace(text="{not valid json")
    client._client = mock_sdk

    with pytest.raises(GeminiServiceError):
        await client.generate_json("hello", ExtractionPayload)

    # Invalid API key (403) must not leak key
    mock_sdk.models.generate_content.side_effect = genai_errors.APIError(
        403, {"error": {"message": f"API key {secret_key} not valid", "status": "PERMISSION_DENIED"}}
    )
    with pytest.raises(GeminiServiceError) as exc_auth:
        await client.generate_text("hello")
    assert secret_key not in str(exc_auth.value)
    assert "authentication" in str(exc_auth.value).lower()

    # Quota exceeded (429)
    mock_sdk.models.generate_content.side_effect = genai_errors.APIError(
        429, {"error": {"message": "Quota exceeded", "status": "RESOURCE_EXHAUSTED"}}
    )
    with pytest.raises(GeminiServiceError) as exc_quota:
        await client.generate_text("hello")
    assert exc_quota.value.http_status == 429

    # Model unavailable (404)
    mock_sdk.models.generate_content.side_effect = genai_errors.APIError(
        404, {"error": {"message": "Model not found", "status": "NOT_FOUND"}}
    )
    with pytest.raises(GeminiServiceError) as exc_model:
        await client.generate_text("hello")
    assert exc_model.value.http_status == 503

    # Timeout and network failures
    mock_sdk.models.generate_content.side_effect = httpx.ReadTimeout("timed out")
    with pytest.raises(GeminiServiceError) as exc_timeout:
        await client.generate_text("hello")
    assert exc_timeout.value.http_status == 504

    mock_sdk.models.generate_content.side_effect = httpx.ConnectError(
        f"Failed calling https://example.test?key={secret_key}"
    )
    with pytest.raises(GeminiServiceError) as exc_net:
        await client.generate_text("hello")
    assert exc_net.value.http_status == 503
    assert secret_key not in str(exc_net.value)

    # Health verification states: key_missing, connected, connection_error
    missing_status = await unconfigured.verify_connection(force_refresh=True)
    assert missing_status["status"] == "key_missing"
    assert missing_status["connected"] is False

    mock_sdk.models.get.return_value = SimpleNamespace(name="models/gemini-2.5-flash")
    ok_status = await client.verify_connection(force_refresh=True)
    assert ok_status["status"] == "connected"
    assert ok_status["connected"] is True

    mock_sdk.models.get.side_effect = genai_errors.APIError(
        403, {"error": {"message": f"Invalid key {secret_key}", "status": "PERMISSION_DENIED"}}
    )
    err_status = await client.verify_connection(force_refresh=True)
    assert err_status["status"] == "connection_error"
    assert err_status["connected"] is False
    assert secret_key not in (err_status.get("error") or "")


@pytest.mark.asyncio
async def test_conflict_cases_a_through_e_and_resolution(test_db):
    """Test ADD, UPDATE, COEXIST, REJECT, NEEDS_CONFIRMATION and user resolution flows."""
    resolver = ConflictResolutionService(client=StubGeminiClient())
    ws = "conflict_test"

    # Initial ADD: User works at Google (Jan 2026)
    res_add = await resolver.process_fact(
        test_db,
        ExtractedFact(
            entity="User",
            entity_type=EntityType.USER,
            attribute="employer",
            value="Google",
            target_type=EntityType.ORGANIZATION,
            relationship="works_at",
            context="employment",
            valid_from="2026-01-01",
            statement_type=StatementType.EXPLICIT,
            confidence=0.98,
        ),
        workspace_id=ws,
        source_text="I joined Google in January 2026.",
    )
    assert res_add.decision == DecisionType.ADD
    google_id = res_add.created_memory.memory_id

    # Case A: Google -> Microsoft with transition cue => UPDATE
    res_update = await resolver.process_fact(
        test_db,
        ExtractedFact(
            entity="User",
            entity_type=EntityType.USER,
            attribute="employer",
            value="Microsoft",
            target_type=EntityType.ORGANIZATION,
            relationship="works_at",
            context="employment",
            valid_from="2026-04-01",
            transition_cue=True,
            replaces_value="Google",
            statement_type=StatementType.EXPLICIT,
            confidence=0.98,
        ),
        workspace_id=ws,
        source_text="I joined Microsoft after leaving Google.",
    )
    assert res_update.decision == DecisionType.UPDATE
    old_google = await test_db.memories.find_one({"memory_id": google_id}, {"_id": 0})
    assert old_google["status"] == MemoryStatus.HISTORICAL.value
    assert old_google["valid_to"] == "2026-04-01"
    assert old_google["superseded_by"] == res_update.created_memory.memory_id

    # Case B: User lives in Ranchi + works in Delhi => COEXIST
    await resolver.process_fact(
        test_db,
        ExtractedFact(
            entity="User",
            attribute="residence",
            value="Ranchi",
            target_type=EntityType.LOCATION,
            relationship="lives_in",
            context="residence",
        ),
        workspace_id=ws,
        source_text="User lives in Ranchi.",
    )
    res_coexist_ctx = await resolver.process_fact(
        test_db,
        ExtractedFact(
            entity="User",
            attribute="work_location",
            value="Delhi",
            target_type=EntityType.LOCATION,
            relationship="works_at",
            context="work_location",
        ),
        workspace_id=ws,
        source_text="I currently work in Delhi.",
    )
    assert res_coexist_ctx.decision == DecisionType.COEXIST

    # Case D: User likes Python + User likes Java => COEXIST
    await resolver.process_fact(
        test_db,
        ExtractedFact(
            entity="User",
            attribute="likes",
            value="Python",
            target_type=EntityType.SKILL,
            relationship="likes",
            context="preference",
        ),
        workspace_id=ws,
    )
    res_coexist_pref = await resolver.process_fact(
        test_db,
        ExtractedFact(
            entity="User",
            attribute="likes",
            value="Java",
            target_type=EntityType.SKILL,
            relationship="likes",
            context="preference",
        ),
        workspace_id=ws,
    )
    assert res_coexist_pref.decision == DecisionType.COEXIST

    # Case C: Server A Python 3.10 vs Python 3.12 => NEEDS_CONFIRMATION
    srv_10 = await resolver.process_fact(
        test_db,
        ExtractedFact(
            entity="Server A",
            entity_type=EntityType.SERVER,
            attribute="python_version",
            value="Python 3.10",
            target_type=EntityType.TECHNOLOGY,
            relationship="uses",
            context="infrastructure",
        ),
        workspace_id=ws,
        source_text="Server A uses Python 3.10.",
    )
    assert srv_10.decision == DecisionType.ADD

    srv_12 = await resolver.process_fact(
        test_db,
        ExtractedFact(
            entity="Server A",
            entity_type=EntityType.SERVER,
            attribute="python_version",
            value="Python 3.12",
            target_type=EntityType.TECHNOLOGY,
            relationship="uses",
            context="infrastructure",
        ),
        workspace_id=ws,
        source_text="Server A uses Python 3.12.",
    )
    assert srv_12.decision == DecisionType.NEEDS_CONFIRMATION
    assert srv_12.conflict_record is not None
    assert srv_12.conflict_record.resolution_status == ResolutionStatus.PENDING

    # Verify original Server A record was NOT overwritten yet (marked disputed)
    srv_doc = await test_db.memories.find_one(
        {"memory_id": srv_10.created_memory.memory_id}, {"_id": 0}
    )
    assert srv_doc["status"] == MemoryStatus.DISPUTED.value

    # Approve update via resolve_conflict
    resolved, new_srv, updated = await resolver.resolve_conflict(
        test_db, srv_12.conflict_record.conflict_id, action="approve_update"
    )
    assert resolved.resolution_status == ResolutionStatus.APPROVED
    assert new_srv is not None and new_srv.value == "Python 3.12"
    assert updated[0].status == MemoryStatus.HISTORICAL

    # Case E: Low-confidence inferred negation against explicit Microsoft record => REJECT
    res_reject = await resolver.process_fact(
        test_db,
        ExtractedFact(
            entity="User",
            attribute="employer",
            value="Microsoft",
            context="employment",
            statement_type=StatementType.INFERRED,
            confidence=0.55,
            is_negation=True,
        ),
        workspace_id=ws,
        source_text="User never worked at Microsoft.",
    )
    assert res_reject.decision == DecisionType.REJECT


@pytest.mark.asyncio
async def test_langgraph_workflow_and_temporal_chat_retrieval(test_db):
    """Test 7-node LangGraph workflow for ingestion, update, and present/past queries."""
    stub_client = StubGeminiClient()
    workflow = MemoryLangGraphWorkflow(
        db=test_db,
        extractor=MemoryExtractionService(client=stub_client),
        retriever=retrieval_service,
        resolver=ConflictResolutionService(client=stub_client),
        client=stub_client,
    )

    ws = "langgraph_test"
    s1 = await workflow.run("I joined Google in January 2026 as a software engineer.", workspace_id=ws)
    assert [step.node for step in s1["trace"]] == [
        "extract_facts",
        "retrieve_memories",
        "detect_conflicts",
        "classify_decision",
        "update_memory",
        "generate_response",
    ]

    s2 = await workflow.run("I left Google and joined Microsoft in April 2026.", workspace_id=ws)
    assert s2["process_results"][0].decision == DecisionType.UPDATE

    q_now = await workflow.run("Where do I currently work?", workspace_id=ws)
    assert "Microsoft" in q_now["assistant_response"]
    assert [step.node for step in q_now["trace"]] == [
        "extract_facts",
        "retrieve_memories",
        "generate_response",
    ]

    q_prev = await workflow.run("Where did I previously work?", workspace_id=ws)
    assert "Google" in q_prev["assistant_response"]


@pytest.mark.asyncio
async def test_demo_workspace_graph_analytics_and_fastapi_routes(test_db):
    """Verify Demo Mode, Graph, Analytics, and FastAPI HTTP routes end-to-end."""
    demo_res = await demo_service.load_reproducible_demo(test_db)
    assert demo_res["workspace_id"] == "demo"
    assert "Microsoft" in demo_res["verification_queries"][0]["answer"]
    assert "Google" in demo_res["verification_queries"][1]["answer"]

    graph = await graph_service.build_graph(test_db, workspace_id="demo")
    assert len(graph.nodes) > 0
    assert any(e.edge_kind == "replaced_by" for e in graph.edges)

    stats = await analytics_service.get_dashboard_stats(test_db, workspace_id="demo")
    assert stats.total_memories >= 8
    assert stats.historical_memories >= 1
    assert stats.pending_conflicts == 1

    # Override FastAPI DB dependency to test HTTP routes directly
    app.dependency_overrides[get_database] = lambda: test_db
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            r_stats = await client.get("/api/dashboard/stats?workspace_id=demo")
            assert r_stats.status_code == 200
            assert r_stats.json()["pending_conflicts"] == 1

            r_mems = await client.get("/api/memories?workspace_id=demo&status=historical")
            assert r_mems.status_code == 200
            assert any(m["value"] == "Google" for m in r_mems.json())

            r_graph = await client.get("/api/memories/graph?workspace_id=demo")
            assert r_graph.status_code == 200
            assert len(r_graph.json()["edges"]) > 0

            r_timeline = await client.get("/api/memories/timeline?workspace_id=demo")
            assert r_timeline.status_code == 200
            assert len(r_timeline.json()) >= 8

            r_analytics = await client.get("/api/analytics?workspace_id=demo")
            assert r_analytics.status_code == 200
            assert r_analytics.json()["total_memories"] >= 8
    finally:
        app.dependency_overrides.clear()
