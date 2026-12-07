import React, { useState } from 'react';
import { AlertOctagon, CheckCircle2, GitMerge, ShieldAlert, XCircle } from 'lucide-react';
import { api } from '../services/api';
import type { ConflictRecord } from '../types/memory';
import { DecisionBadge, StatusBadge } from './StatusBadge';

interface Props {
  conflicts: ConflictRecord[];
  workspaceId: string;
  onResolved: () => void;
}

export const ConflictResolutionPanel: React.FC<Props> = ({ conflicts, workspaceId, onResolved }) => {
  const [busyId, setBusyId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const pending = conflicts.filter((c) => c.resolution_status === 'pending');

  const handleAction = async (
    conflictId: string,
    action: 'approve_update' | 'approve_coexist' | 'reject'
  ) => {
    setBusyId(conflictId);
    setError(null);
    try {
      await api.resolveConflict(conflictId, action, workspaceId);
      onResolved();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to resolve conflict');
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="rounded-2xl border border-slate-800 bg-navy-900/80 p-5">
      <div className="flex items-center justify-between gap-3 mb-4">
        <div className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-amber-500/15 border border-amber-500/30 text-amber-400">
            <ShieldAlert className="w-5 h-5" />
          </div>
          <div>
            <h2 className="text-base font-semibold text-white">Conflict Resolution Panel</h2>
            <p className="text-xs text-slate-400">
              Review disputed facts before updating active long-term memories
            </p>
          </div>
        </div>
        <span className="rounded-full bg-amber-500/15 border border-amber-500/30 px-3 py-1 text-xs font-semibold text-amber-300">
          {pending.length} Pending
        </span>
      </div>

      {error && (
        <div className="mb-4 rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-200">
          {error}
        </div>
      )}

      {pending.length === 0 ? (
        <div className="rounded-xl border border-slate-800/80 bg-navy-950/60 p-6 text-center text-sm text-slate-400">
          <CheckCircle2 className="w-6 h-6 text-emerald-400 mx-auto mb-2" />
          No pending conflicts awaiting confirmation.
        </div>
      ) : (
        <div className="space-y-4">
          {pending.map((conflict) => (
            <div
              key={conflict.conflict_id}
              className="rounded-xl border border-amber-500/30 bg-navy-950/75 p-4 space-y-3 animate-slide-up"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <AlertOctagon className="w-4 h-4 text-amber-400" />
                  <span className="text-xs font-mono text-slate-400">{conflict.conflict_id}</span>
                  <span className="rounded bg-slate-800 px-2 py-0.5 text-[11px] font-medium text-slate-300">
                    {conflict.conflict_type}
                  </span>
                </div>
                <div className="flex items-center gap-2">
                  <DecisionBadge decision={conflict.decision} />
                  <span className="text-xs text-slate-400">
                    Confidence: <strong className="text-slate-200">{Math.round(conflict.confidence * 100)}%</strong>
                  </span>
                </div>
              </div>

              <div className="grid gap-3 md:grid-cols-2">
                <div className="rounded-lg border border-slate-800 bg-navy-900/90 p-3">
                  <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-400 mb-1.5">
                    Existing Memory
                  </p>
                  {conflict.existing_memories.length > 0 ? (
                    conflict.existing_memories.map((mem) => (
                      <div key={mem.memory_id} className="space-y-1">
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-sm font-medium text-white">
                            {mem.entity} · {mem.attribute.replace('_', ' ')} ={' '}
                            <span className="text-amber-300">{mem.value}</span>
                          </span>
                          <StatusBadge status={mem.status} />
                        </div>
                        <p className="text-xs text-slate-400">
                          Source: {mem.source_type} · Recorded {new Date(mem.recorded_at).toLocaleString()}
                        </p>
                      </div>
                    ))
                  ) : (
                    <p className="text-xs text-slate-400">IDs: {conflict.existing_memory_ids.join(', ')}</p>
                  )}
                </div>

                <div className="rounded-lg border border-cyan-500/25 bg-cyan-500/5 p-3">
                  <p className="text-[11px] font-semibold uppercase tracking-wider text-cyan-300 mb-1.5">
                    New Information
                  </p>
                  <p className="text-sm font-medium text-white">
                    {conflict.new_fact.entity} · {conflict.new_fact.attribute.replace('_', ' ')} ={' '}
                    <span className="text-cyan-300">{conflict.new_fact.value}</span>
                  </p>
                  <p className="text-xs text-slate-400 mt-1">
                    Context: {conflict.new_fact.context} · Source: {conflict.new_fact.source_type}
                  </p>
                </div>
              </div>

              <div className="rounded-lg bg-slate-900/70 px-3 py-2.5 text-xs text-slate-300 space-y-1">
                <p>
                  <strong className="text-slate-100">Recommended Action:</strong> {conflict.recommended_action}
                </p>
                <p>
                  <strong className="text-slate-100">Reasoning Summary:</strong> {conflict.reason}
                </p>
                {conflict.evidence && (
                  <p className="text-slate-400">
                    <strong className="text-slate-300">Evidence:</strong> {conflict.evidence}
                  </p>
                )}
              </div>

              <div className="flex flex-wrap items-center justify-end gap-2 pt-1">
                <button
                  disabled={busyId === conflict.conflict_id}
                  onClick={() => handleAction(conflict.conflict_id, 'reject')}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-rose-500/40 bg-rose-500/15 px-3 py-1.5 text-xs font-medium text-rose-200 hover:bg-rose-500/25 disabled:opacity-50 transition"
                >
                  <XCircle className="w-3.5 h-3.5" /> Reject Update
                </button>
                <button
                  disabled={busyId === conflict.conflict_id}
                  onClick={() => handleAction(conflict.conflict_id, 'approve_coexist')}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-indigo-500/40 bg-indigo-500/15 px-3 py-1.5 text-xs font-medium text-indigo-200 hover:bg-indigo-500/25 disabled:opacity-50 transition"
                >
                  <GitMerge className="w-3.5 h-3.5" /> Allow Coexistence
                </button>
                <button
                  disabled={busyId === conflict.conflict_id}
                  onClick={() => handleAction(conflict.conflict_id, 'approve_update')}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-cyan-500 px-3.5 py-1.5 text-xs font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-50 transition"
                >
                  <CheckCircle2 className="w-3.5 h-3.5" /> Approve Update
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
