import React, { useCallback, useEffect, useState } from 'react';
import { Filter, RefreshCw, Search } from 'lucide-react';
import { MemoryDetailDrawer } from '../components/MemoryDetailDrawer';
import { EmptyState, ErrorState, LoadingState } from '../components/StateViews';
import { StatementBadge, StatusBadge } from '../components/StatusBadge';
import { useWorkspace } from '../hooks/useWorkspace';
import { api } from '../services/api';
import type { MemoryRecord } from '../types/memory';

const STATUS_TABS = ['all', 'active', 'historical', 'disputed'] as const;

export const ExplorerPage: React.FC = () => {
  const { workspaceId } = useWorkspace();
  const [memories, setMemories] = useState<MemoryRecord[]>([]);
  const [statusFilter, setStatusFilter] = useState<string>('all');
  const [statementFilter, setStatementFilter] = useState<string>('all');
  const [search, setSearch] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selected, setSelected] = useState<MemoryRecord | null>(null);

  const loadMemories = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.getMemories({
        workspaceId,
        status: statusFilter,
        statementType: statementFilter,
        search,
      });
      setMemories(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load memories');
    } finally {
      setLoading(false);
    }
  }, [workspaceId, statusFilter, statementFilter, search]);

  useEffect(() => {
    loadMemories();
  }, [loadMemories]);

  return (
    <div className="space-y-6 animate-fade-in">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-white">Memory Explorer</h1>
          <p className="text-sm text-slate-400 mt-1">
            Inspect active, historical, and disputed memories with full provenance and temporal lineage
          </p>
        </div>
        <button
          onClick={loadMemories}
          className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 bg-navy-900 px-3.5 py-2 text-xs font-medium text-slate-200 hover:border-slate-500 transition"
        >
          <RefreshCw className="w-3.5 h-3.5" /> Refresh
        </button>
      </div>

      {/* Filter & Search Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-800 bg-navy-900/80 p-4">
        <div className="flex flex-wrap items-center gap-1.5">
          {STATUS_TABS.map((tab) => (
            <button
              key={tab}
              onClick={() => setStatusFilter(tab)}
              className={`rounded-xl px-3.5 py-1.5 text-xs font-semibold capitalize transition ${
                statusFilter === tab
                  ? 'bg-cyan-500 text-slate-950'
                  : 'bg-navy-950 text-slate-400 hover:text-white border border-slate-800'
              }`}
            >
              {tab}
            </button>
          ))}
        </div>

        <div className="flex flex-wrap items-center gap-2.5 flex-1 justify-end">
          <div className="flex items-center gap-1.5 rounded-xl border border-slate-700 bg-navy-950 px-3 py-1.5 text-xs">
            <Filter className="w-3.5 h-3.5 text-slate-400" />
            <select
              value={statementFilter}
              onChange={(e) => setStatementFilter(e.target.value)}
              className="bg-transparent text-slate-200 focus:outline-none"
            >
              <option value="all" className="bg-navy-900">All Origins</option>
              <option value="explicit" className="bg-navy-900">Explicit Only</option>
              <option value="inferred" className="bg-navy-900">Inferred Only</option>
            </select>
          </div>

          <div className="relative min-w-[240px]">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search entity, value, context..."
              className="w-full rounded-xl border border-slate-700 bg-navy-950 pl-9 pr-3 py-1.5 text-xs text-white placeholder-slate-500 focus:border-cyan-500 focus:outline-none"
            />
          </div>
        </div>
      </div>

      {loading ? (
        <LoadingState label="Querying MongoDB memories..." />
      ) : error ? (
        <ErrorState message={error} onRetry={loadMemories} />
      ) : memories.length === 0 ? (
        <EmptyState
          title="No matching memories found"
          description="Try clearing your search filters, chatting to add new facts, or switching to the Demo Workspace."
        />
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {memories.map((mem) => (
            <button
              key={mem.memory_id}
              onClick={() => setSelected(mem)}
              className="text-left rounded-2xl border border-slate-800 bg-navy-900/80 p-5 hover:border-cyan-500/40 transition group"
            >
              <div className="flex items-start justify-between gap-3">
                <div>
                  <span className="text-[11px] font-mono text-slate-500">{mem.memory_id}</span>
                  <h3 className="text-base font-bold text-white group-hover:text-cyan-300 transition">
                    {mem.entity} · <span className="text-slate-300 font-medium">{mem.attribute.replace('_', ' ')}</span>
                  </h3>
                  <p className="text-lg font-semibold text-cyan-400 mt-0.5">{mem.value}</p>
                </div>
                <div className="flex flex-col items-end gap-1.5">
                  <StatusBadge status={mem.status} />
                  <StatementBadge type={mem.statement_type} />
                </div>
              </div>

              <div className="mt-3 pt-3 border-t border-slate-800/80 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-400">
                <span>
                  Context: <strong className="text-slate-200">{mem.context}</strong>
                </span>
                <span>
                  Confidence: <strong className="text-slate-200">{Math.round(mem.confidence * 100)}%</strong>
                </span>
                <span>
                  Valid: {mem.valid_from || '—'} → {mem.valid_to || (mem.status === 'active' ? 'present' : '—')}
                </span>
              </div>
            </button>
          ))}
        </div>
      )}

      <MemoryDetailDrawer memory={selected} onClose={() => setSelected(null)} />
    </div>
  );
};
