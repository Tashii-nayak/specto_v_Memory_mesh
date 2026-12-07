"""Pydantic models for MemoryMesh facts, conflicts, timeline, graph, and workflow."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, field_validator


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).isoformat()


class MemoryStatus(str, Enum):
    ACTIVE = "active"
    HISTORICAL = "historical"
    DISPUTED = "disputed"
    REJECTED = "rejected"


class StatementType(str, Enum):
    EXPLICIT = "explicit"
    INFERRED = "inferred"


class DecisionType(str, Enum):
    ADD = "ADD"
    UPDATE = "UPDATE"
    COEXIST = "COEXIST"
    REJECT = "REJECT"
    NEEDS_CONFIRMATION = "NEEDS_CONFIRMATION"


class ResolutionStatus(str, Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    AUTO_RESOLVED = "auto_resolved"


class TimelineEventType(str, Enum):
    CREATED = "created"
    UPDATED = "updated"
    SUPERSEDED = "superseded"
    CONFLICT_DETECTED = "conflict_detected"
    CONFIRMED = "confirmed"
    REJECTED = "rejected"
    COEXISTED = "coexisted"


class EntityType(str, Enum):
    USER = "User"
    ORGANIZATION = "Organization"
    LOCATION = "Location"
    SKILL = "Skill"
    TECHNOLOGY = "Technology"
    SERVER = "Server"
    EVENT = "Event"
    OTHER = "Other"


class ExtractedFact(BaseModel):
    """Structured memory fact extracted from user text."""

    entity: str = Field(..., min_length=1, description="Primary subject entity, e.g. User, Server A")
    entity_type: EntityType = Field(default=EntityType.USER)
    attribute: str = Field(..., min_length=1, description="Normalized attribute name, e.g. employer, location")
    value: str = Field(..., min_length=1, description="Attribute value, e.g. Google, Microsoft")
    target_type: EntityType = Field(default=EntityType.OTHER, description="Graph node type for the value entity")
    relationship: str = Field(default="related_to", description="Semantic relationship predicate, e.g. works_at")
    context: str = Field(default="general", description="Domain context, e.g. employment, residence, preference")
    valid_from: Optional[str] = Field(default=None, description="ISO date when true in real world if explicitly stated")
    valid_to: Optional[str] = Field(default=None, description="ISO date when validity ended if explicitly stated")
    source_type: str = Field(default="user_message")
    statement_type: StatementType = Field(default=StatementType.EXPLICIT)
    confidence: float = Field(default=0.9, ge=0.0, le=1.0)
    is_negation: bool = Field(default=False, description="True if the message explicitly negates or denies a fact")
    transition_cue: bool = Field(
        default=False,
        description="True if message explicitly states a transition/replacement (e.g. left X and joined Y, migrated from A to B)",
    )
    replaces_value: Optional[str] = Field(default=None, description="Prior value explicitly replaced by this fact")
    raw_excerpt: Optional[str] = Field(default=None, description="Supporting phrase from source text")

    @field_validator("valid_from", "valid_to", mode="before")
    @classmethod
    def normalize_empty_date(cls, v: Any) -> Optional[str]:
        if v is None:
            return None
        text = str(v).strip()
        if not text or text.lower() in {"null", "none", "unknown", "n/a"}:
            return None
        return text

    @field_validator("attribute", "context", "relationship", mode="before")
    @classmethod
    def normalize_snake_case(cls, v: Any) -> str:
        text = str(v or "").strip().lower().replace(" ", "_").replace("-", "_")
        return text or "general"


class MemoryRecord(BaseModel):
    """Persisted memory document in MongoDB with full temporal and provenance metadata."""

    memory_id: str
    workspace_id: str = "default"
    entity: str
    entity_type: str = "User"
    attribute: str
    value: str
    target_type: str = "Other"
    relationship: str = "related_to"
    context: str = "general"
    status: MemoryStatus = MemoryStatus.ACTIVE

    # Bi-temporal fields: Valid time vs Recorded time
    valid_from: Optional[str] = None
    valid_to: Optional[str] = None
    recorded_at: str = Field(default_factory=utc_now_iso)
    updated_at: str = Field(default_factory=utc_now_iso)

    # Provenance fields
    source_id: str
    source_type: str = "user_message"
    source_reference: str
    extraction_method: str = "gemini"
    statement_type: StatementType = StatementType.EXPLICIT
    confidence: float = Field(default=0.95, ge=0.0, le=1.0)

    # Lineage fields
    superseded_by: Optional[str] = None
    supersedes: Optional[str] = None
    pending_conflict_id: Optional[str] = None
    is_demo: bool = False


class ExtractionRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=5000)
    workspace_id: str = Field(default="default")
    source_type: str = Field(default="user_message")
    source_reference: Optional[str] = None
    save_to_db: bool = Field(default=True)


class ExtractionResponse(BaseModel):
    message: str
    facts: List[ExtractedFact]
    saved_memories: List[MemoryRecord] = Field(default_factory=list)
    extraction_method: str = "gemini"
    warning: Optional[str] = None


class ConflictLLMDecision(BaseModel):
    """Structured decision returned by rule engine or Gemini conflict classifier."""

    decision: DecisionType
    reason: str
    conflicting_memory_ids: List[str] = Field(default_factory=list)
    confidence: float = Field(default=0.85, ge=0.0, le=1.0)
    evidence: str = ""
    requires_confirmation: bool = False
    conflict_type: str = "none"


class ConflictRecord(BaseModel):
    """Persisted conflict or pending confirmation decision."""

    conflict_id: str
    workspace_id: str = "default"
    new_fact: ExtractedFact
    source_id: str
    source_reference: str
    existing_memory_ids: List[str] = Field(default_factory=list)
    existing_memories: List[MemoryRecord] = Field(default_factory=list)
    conflict_type: str
    decision: DecisionType
    recommended_action: str
    reason: str
    evidence: str = ""
    confidence: float = Field(default=0.85, ge=0.0, le=1.0)
    requires_confirmation: bool = False
    resolution_status: ResolutionStatus = ResolutionStatus.PENDING
    resulting_memory_id: Optional[str] = None
    created_at: str = Field(default_factory=utc_now_iso)
    resolved_at: Optional[str] = None
    resolution_note: Optional[str] = None
    is_demo: bool = False


class ProcessMemoryRequest(BaseModel):
    message: Optional[str] = None
    fact: Optional[ExtractedFact] = None
    workspace_id: str = Field(default="default")
    source_type: str = Field(default="user_message")
    source_reference: Optional[str] = None


class FactProcessResult(BaseModel):
    fact: ExtractedFact
    decision: DecisionType
    reason: str
    evidence: str = ""
    confidence: float
    conflict_type: str
    requires_confirmation: bool
    created_memory: Optional[MemoryRecord] = None
    superseded_memories: List[MemoryRecord] = Field(default_factory=list)
    related_memories: List[MemoryRecord] = Field(default_factory=list)
    conflict_record: Optional[ConflictRecord] = None


class ProcessMemoryResponse(BaseModel):
    workspace_id: str
    results: List[FactProcessResult]
    warning: Optional[str] = None


class ResolveConflictRequest(BaseModel):
    conflict_id: str
    action: str = Field(..., pattern="^(approve_update|approve_coexist|reject)$")
    note: Optional[str] = None
    workspace_id: str = Field(default="default")


class ResolveConflictResponse(BaseModel):
    conflict: ConflictRecord
    created_memory: Optional[MemoryRecord] = None
    updated_memories: List[MemoryRecord] = Field(default_factory=list)
    message: str


class TimelineEvent(BaseModel):
    event_id: str
    workspace_id: str = "default"
    event_type: TimelineEventType
    memory_id: Optional[str] = None
    related_memory_ids: List[str] = Field(default_factory=list)
    conflict_id: Optional[str] = None
    summary: str
    old_state: Optional[Dict[str, Any]] = None
    new_state: Optional[Dict[str, Any]] = None
    source_type: str = "user_message"
    timestamp: str = Field(default_factory=utc_now_iso)
    is_demo: bool = False


class GraphNode(BaseModel):
    id: str
    label: str
    node_kind: str  # entity | fact
    entity_type: str
    status: Optional[str] = None  # active | historical | disputed | inferred
    statement_type: Optional[str] = None
    memory: Optional[MemoryRecord] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)


class GraphEdge(BaseModel):
    id: str
    source: str
    target: str
    label: str
    edge_kind: str  # relationship | replaced_by | related_to
    status: str = "active"


class KnowledgeGraphResponse(BaseModel):
    workspace_id: str
    nodes: List[GraphNode]
    edges: List[GraphEdge]
    is_demo: bool = False


class DashboardStatsResponse(BaseModel):
    workspace_id: str
    total_memories: int
    active_memories: int
    historical_memories: int
    disputed_memories: int
    inferred_memories: int
    conflicts_detected: int
    pending_conflicts: int
    resolved_conflicts: int
    memory_updates: int
    recent_events: List[TimelineEvent]
    is_demo: bool = False


class ActivityPoint(BaseModel):
    date: str
    created: int = 0
    updated: int = 0
    conflicts: int = 0


class SourceDistributionItem(BaseModel):
    source_type: str
    count: int


class StatusBreakdownItem(BaseModel):
    status: str
    count: int


class AnalyticsResponse(BaseModel):
    workspace_id: str
    total_memories: int
    active_memories: int
    historical_memories: int
    disputed_memories: int
    pending_conflicts: int
    resolved_conflicts: int
    memory_updates: int
    source_distribution: List[SourceDistributionItem]
    status_breakdown: List[StatusBreakdownItem]
    activity_over_time: List[ActivityPoint]
    decision_counts: Dict[str, int]
    is_demo: bool = False


class WorkflowTraceStep(BaseModel):
    node: str
    status: str
    detail: str


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=5000)
    workspace_id: str = Field(default="default")
    source_type: str = Field(default="user_message")


class ChatResponse(BaseModel):
    message_id: str
    workspace_id: str
    user_message: str
    assistant_response: str
    intent: str
    extracted_facts: List[ExtractedFact] = Field(default_factory=list)
    decisions: List[FactProcessResult] = Field(default_factory=list)
    pending_confirmations: List[ConflictRecord] = Field(default_factory=list)
    supporting_memories: List[MemoryRecord] = Field(default_factory=list)
    workflow_trace: List[WorkflowTraceStep] = Field(default_factory=list)
    response_mode: str = "fallback"
    warning: Optional[str] = None
    created_at: str = Field(default_factory=utc_now_iso)


class ChatHistoryItem(BaseModel):
    message_id: str
    workspace_id: str
    role: str
    content: str
    extracted_facts: List[ExtractedFact] = Field(default_factory=list)
    decisions: List[Dict[str, Any]] = Field(default_factory=list)
    supporting_memory_ids: List[str] = Field(default_factory=list)
    pending_conflict_ids: List[str] = Field(default_factory=list)
    workflow_trace: List[WorkflowTraceStep] = Field(default_factory=list)
    created_at: str
    is_demo: bool = False
