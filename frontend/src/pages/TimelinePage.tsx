import React, { useCallback, useEffect, useState } from 'react';
import { Clock, RefreshCw } from 'lucide-react';
import { EmptyState, ErrorState, LoadingState } from '../components/StateViews';
import { useWorkspace } from '../hooks/useWorkspace';
import { api } from '../services/api';
import type { TimelineEvent } from '../types/memory';

const EVENT_COLORS: Record<string, string> = {
  created: 'border-emerald-500/40 bg-emerald-500/15 text-emerald-300',
  updated: 'border-cyan-500/40 bg-cyan-500/15 text-cyan-300',
  superseded: 'border-slate-500/40 bg-slate-500/15 text-slate-300',
  conflict_detected: 'border-amber-500/40 bg-amber-500/15 text-amber-300',
  confirmed: 'border-teal-500/40 bg-teal-500/15 text-teal-300',
  rejected: 'border-rose-500/40 bg-rose-500/15 text-rose-300',
  coexisted: 'border-indigo-500/40 bg-indigo-500/15 text-indigo-300',
};

export const TimelinePage: React.FC = () => {
  const { workspaceId } = useWorkspace();
  const [events, setEvents] = useState<TimelineEvent[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadTimeline = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.getTimeline(workspaceId);
      setEvents(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load memory timeline');
    } finally {
      setLoading(false);
    }
  }, [workspaceId]);

  useEffect(() => {
    loadTimeline();
  }, [loadTimeline]);

  return (
    <div className="space-y-6 animate-fade-in">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-white">Memory Timeline</h1>
          <p className="text-sm text-slate-400 mt-1">
            Chronological audit trail of memory creation, updates, conflicts, and historical transitions
          </p>
        </div>
        <button
          onClick={loadTimeline}
          className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 bg-navy-900 px-3.5 py-2 text-xs font-medium text-slate-200 hover:border-slate-500 transition"
        >
          <RefreshCw className="w-3.5 h-3.5" /> Refresh
        </button>
      </div>

      {loading ? (
        <LoadingState label="Loading chronological events..." />
      ) : error ? (
        <ErrorState message={error} onRetry={loadTimeline} />
      ) : events.length === 0 ? (
        <EmptyState
          title="Timeline is empty"
          description="Events will appear here automatically as memories are extracted, updated, or disputed."
        />
      ) : (
        <div className="relative pl-6 space-y-5 before:content-[''] before:absolute before:left-2.5 before:top-2 before:bottom-2 before:w-px before:bg-slate-800">
          {events.map((evt) => (
            <div key={evt.event_id} className="relative">
              <span className="absolute -left-[22px] top-4 h-3.5 w-3.5 rounded-full border-2 border-navy-950 bg-cyan-400 shadow" />
              <div className="rounded-2xl border border-slate-800 bg-navy-900/80 p-5 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <span
                      className={`rounded-md border px-2.5 py-0.5 text-[11px] font-semibold uppercase ${
                        EVENT_COLORS[evt.event_type] || EVENT_COLORS.created
                      }`}
                    >
                      {evt.event_type.replace('_', ' ')}
                    </span>
                    <span className="text-xs font-mono text-slate-500">{evt.event_id}</span>
                  </div>
                  <span className="inline-flex items-center gap-1 text-xs text-slate-400">
                    <Clock className="w-3.5 h-3.5" /> {new Date(evt.timestamp).toLocaleString()}
                  </span>
                </div>

                <p className="text-sm font-medium text-white">{evt.summary}</p>

                <div className="flex flex-wrap gap-3 text-xs text-slate-400">
                  <span>Source: {evt.source_type}</span>
                  {evt.memory_id && <span className="font-mono">Memory: {evt.memory_id}</span>}
                  {evt.conflict_id && <span className="font-mono text-amber-300">Conflict: {evt.conflict_id}</span>}
                </div>

                {(evt.old_state || evt.new_state) && (
                  <div className="grid gap-3 md:grid-cols-2 pt-2">
                    {evt.old_state && (
                      <div className="rounded-xl border border-slate-800 bg-navy-950/70 p-3 text-xs">
                        <p className="text-[11px] font-semibold uppercase text-slate-400 mb-1">Previous State</p>
                        <p className="text-slate-200">
                          {String(evt.old_state.entity || '')} · {String(evt.old_state.attribute || '')} ={' '}
                          <span className="text-amber-300">{String(evt.old_state.value || '')}</span>
                        </p>
                        <p className="text-slate-500 mt-0.5">
                          Status: {String(evt.old_state.status || '—')} · valid_to:{' '}
                          {String(evt.old_state.valid_to || 'null')}
                        </p>
                      </div>
                    )}
                    {evt.new_state && (
                      <div className="rounded-xl border border-cyan-500/20 bg-cyan-500/5 p-3 text-xs">
                        <p className="text-[11px] font-semibold uppercase text-cyan-300 mb-1">New / Resulting State</p>
                        <p className="text-slate-100">
                          {String(evt.new_state.entity || '')} · {String(evt.new_state.attribute || '')} ={' '}
                          <span className="text-cyan-300">{String(evt.new_state.value || '')}</span>
                        </p>
                        <p className="text-slate-400 mt-0.5">
                          Status: {String(evt.new_state.status || 'proposed')} · valid_from:{' '}
                          {String(evt.new_state.valid_from || 'null')}
                        </p>
                      </div>
                    )}
                  </div>
                )}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
