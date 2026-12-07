export type MemoryStatus = 'active' | 'historical' | 'disputed' | 'rejected';
export type StatementType = 'explicit' | 'inferred';
export type DecisionType = 'ADD' | 'UPDATE' | 'COEXIST' | 'REJECT' | 'NEEDS_CONFIRMATION';
export type ResolutionStatus = 'pending' | 'approved' | 'rejected' | 'auto_resolved';

export interface ExtractedFact {
  entity: string;
  entity_type: string;
  attribute: string;
  value: string;
  target_type: string;
  relationship: string;
  context: string;
  valid_from?: string | null;
  valid_to?: string | null;
  source_type: string;
  statement_type: StatementType;
  confidence: number;
  is_negation?: boolean;
  transition_cue?: boolean;
  replaces_value?: string | null;
  raw_excerpt?: string | null;
}

export interface MemoryRecord {
  memory_id: string;
  workspace_id: string;
  entity: string;
  entity_type: string;
  attribute: string;
  value: string;
  target_type: string;
  relationship: string;
  context: string;
  status: MemoryStatus;
  valid_from?: string | null;
  valid_to?: string | null;
  recorded_at: string;
  updated_at: string;
  source_id: string;
  source_type: string;
  source_reference: string;
  extraction_method: string;
  statement_type: StatementType;
  confidence: number;
  superseded_by?: string | null;
  supersedes?: string | null;
  pending_conflict_id?: string | null;
  is_demo: boolean;
}

export interface ConflictRecord {
  conflict_id: string;
  workspace_id: string;
  new_fact: ExtractedFact;
  source_id: string;
  source_reference: string;
  existing_memory_ids: string[];
  existing_memories: MemoryRecord[];
  conflict_type: string;
  decision: DecisionType;
  recommended_action: string;
  reason: string;
  evidence: string;
  confidence: number;
  requires_confirmation: boolean;
  resolution_status: ResolutionStatus;
  resulting_memory_id?: string | null;
  created_at: string;
  resolved_at?: string | null;
  resolution_note?: string | null;
  is_demo: boolean;
}

export interface TimelineEvent {
  event_id: string;
  workspace_id: string;
  event_type: string;
  memory_id?: string | null;
  related_memory_ids: string[];
  conflict_id?: string | null;
  summary: string;
  old_state?: Record<string, unknown> | null;
  new_state?: Record<string, unknown> | null;
  source_type: string;
  timestamp: string;
  is_demo: boolean;
}

export interface DashboardStats {
  workspace_id: string;
  total_memories: number;
  active_memories: number;
  historical_memories: number;
  disputed_memories: number;
  inferred_memories: number;
  conflicts_detected: number;
  pending_conflicts: number;
  resolved_conflicts: number;
  memory_updates: number;
  recent_events: TimelineEvent[];
  is_demo: boolean;
}

export interface AnalyticsData {
  workspace_id: string;
  total_memories: number;
  active_memories: number;
  historical_memories: number;
  disputed_memories: number;
  pending_conflicts: number;
  resolved_conflicts: number;
  memory_updates: number;
  source_distribution: { source_type: string; count: number }[];
  status_breakdown: { status: string; count: number }[];
  activity_over_time: { date: string; created: number; updated: number; conflicts: number }[];
  decision_counts: Record<string, number>;
  is_demo: boolean;
}

export interface GraphNodeDTO {
  id: string;
  label: string;
  node_kind: 'entity' | 'fact';
  entity_type: string;
  status?: 'active' | 'historical' | 'disputed' | 'inferred' | null;
  statement_type?: string | null;
  memory?: MemoryRecord | null;
  metadata: Record<string, unknown>;
}

export interface GraphEdgeDTO {
  id: string;
  source: string;
  target: string;
  label: string;
  edge_kind: string;
  status: string;
}

export interface KnowledgeGraphData {
  workspace_id: string;
  nodes: GraphNodeDTO[];
  edges: GraphEdgeDTO[];
  is_demo: boolean;
}

export interface FactProcessResult {
  fact: ExtractedFact;
  decision: DecisionType;
  reason: string;
  evidence: string;
  confidence: number;
  conflict_type: string;
  requires_confirmation: boolean;
  created_memory?: MemoryRecord | null;
  superseded_memories: MemoryRecord[];
  related_memories: MemoryRecord[];
  conflict_record?: ConflictRecord | null;
}

export interface WorkflowTraceStep {
  node: string;
  status: string;
  detail: string;
}

export interface ChatResponse {
  message_id: string;
  workspace_id: string;
  user_message: string;
  assistant_response: string;
  intent: string;
  extracted_facts: ExtractedFact[];
  decisions: FactProcessResult[];
  pending_confirmations: ConflictRecord[];
  supporting_memories: MemoryRecord[];
  workflow_trace: WorkflowTraceStep[];
  warning?: string | null;
  created_at: string;
}

export interface ChatHistoryItem {
  message_id: string;
  workspace_id: string;
  role: 'user' | 'assistant';
  content: string;
  extracted_facts: ExtractedFact[];
  decisions: Array<{
    decision: DecisionType;
    reason: string;
    entity: string;
    attribute: string;
    value: string;
    confidence: number;
    created_memory_id?: string | null;
    conflict_id?: string | null;
  }>;
  supporting_memory_ids: string[];
  pending_conflict_ids: string[];
  workflow_trace: WorkflowTraceStep[];
  created_at: string;
  is_demo: boolean;
}

export interface ExtractionResponse {
  message: string;
  facts: ExtractedFact[];
  saved_memories: MemoryRecord[];
  extraction_method: string;
  warning?: string | null;
}

export interface HealthStatus {
  status: string;
  app: string;
  environment: string;
  mongodb: { connected: boolean; database?: string; error?: string };
  gemini_configured: boolean;
  gemini_connected?: boolean;
  gemini_status?: 'connected' | 'key_missing' | 'connection_error';
  gemini_error?: string | null;
  gemini_model: string;
  embedding_backend: string;
}

export interface DemoLoadResponse {
  workspace_id: string;
  is_demo: boolean;
  steps: Array<{
    step: number;
    label: string;
    decision: string;
    memory_id?: string | null;
    superseded_ids?: string[];
    conflict_id?: string | null;
  }>;
  verification_queries: Array<{ question: string; answer: string }>;
}
