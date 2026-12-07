import type {
  AnalyticsData,
  ChatHistoryItem,
  ChatResponse,
  ConflictRecord,
  DashboardStats,
  DemoLoadResponse,
  ExtractionResponse,
  HealthStatus,
  KnowledgeGraphData,
  MemoryRecord,
  TimelineEvent,
} from '../types/memory';

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.replace(/\/$/, '') || 'http://localhost:8000';

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: {
      'Content-Type': 'application/json',
      ...(init?.headers || {}),
    },
    ...init,
  });

  if (!res.ok) {
    let detail = `Request failed with status ${res.status}`;
    try {
      const payload = await res.json();
      if (typeof payload?.detail === 'string') {
        detail = payload.detail;
      }
    } catch {
      // ignore non-json error body
    }
    throw new Error(detail);
  }

  return res.json() as Promise<T>;
}

export const api = {
  getHealth: () => request<HealthStatus>('/health'),

  getDashboardStats: (workspaceId: string) =>
    request<DashboardStats>(`/api/dashboard/stats?workspace_id=${encodeURIComponent(workspaceId)}`),

  getAnalytics: (workspaceId: string) =>
    request<AnalyticsData>(`/api/analytics?workspace_id=${encodeURIComponent(workspaceId)}`),

  getMemories: (params: {
    workspaceId: string;
    status?: string;
    search?: string;
    statementType?: string;
  }) => {
    const sp = new URLSearchParams({ workspace_id: params.workspaceId });
    if (params.status && params.status !== 'all') sp.set('status', params.status);
    if (params.search?.trim()) sp.set('search', params.search.trim());
    if (params.statementType && params.statementType !== 'all') {
      sp.set('statement_type', params.statementType);
    }
    return request<MemoryRecord[]>(`/api/memories?${sp.toString()}`);
  },

  getMemoryHistory: (memoryId: string) =>
    request<{ memory: MemoryRecord; lineage: MemoryRecord[]; events: TimelineEvent[] }>(
      `/api/memories/history/${encodeURIComponent(memoryId)}`
    ),

  getTimeline: (workspaceId: string) =>
    request<TimelineEvent[]>(`/api/memories/timeline?workspace_id=${encodeURIComponent(workspaceId)}`),

  getGraph: (workspaceId: string) =>
    request<KnowledgeGraphData>(`/api/memories/graph?workspace_id=${encodeURIComponent(workspaceId)}`),

  getConflicts: (workspaceId: string, resolutionStatus = 'all') => {
    const sp = new URLSearchParams({ workspace_id: workspaceId });
    if (resolutionStatus !== 'all') sp.set('resolution_status', resolutionStatus);
    return request<ConflictRecord[]>(`/api/memories/conflicts?${sp.toString()}`);
  },

  extractMemories: (message: string, workspaceId: string, saveToDb = true) =>
    request<ExtractionResponse>('/api/memories/extract', {
      method: 'POST',
      body: JSON.stringify({
        message,
        workspace_id: workspaceId,
        save_to_db: saveToDb,
      }),
    }),

  resolveConflict: (
    conflictId: string,
    action: 'approve_update' | 'approve_coexist' | 'reject',
    workspaceId: string,
    note?: string
  ) =>
    request<{ conflict: ConflictRecord; message: string }>('/api/memories/resolve', {
      method: 'POST',
      body: JSON.stringify({
        conflict_id: conflictId,
        action,
        workspace_id: workspaceId,
        note,
      }),
    }),

  sendChatMessage: (message: string, workspaceId: string) =>
    request<ChatResponse>('/api/chat', {
      method: 'POST',
      body: JSON.stringify({
        message,
        workspace_id: workspaceId,
      }),
    }),

  getChatHistory: (workspaceId: string) =>
    request<ChatHistoryItem[]>(`/api/chat/history?workspace_id=${encodeURIComponent(workspaceId)}`),

  loadDemo: () =>
    request<DemoLoadResponse>('/api/demo/load', {
      method: 'POST',
    }),

  resetDemo: () =>
    request<{ workspace_id: string; reset: boolean }>('/api/demo/reset', {
      method: 'DELETE',
    }),
};
