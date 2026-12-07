import React, { useEffect, useState } from 'react';
import { Clock, FileText, GitCommit, ShieldCheck, X } from 'lucide-react';
import { api } from '../services/api';
import type { MemoryRecord, TimelineEvent } from '../types/memory';
import { StatementBadge, StatusBadge } from './StatusBadge';

interface Props {
  memory: MemoryRecord | null;
  onClose: () => void;
}

export const MemoryDetailDrawer: React.FC<Props> = ({ memory, onClose }) => {
  const [lineage, setLineage] = useState<MemoryRecord[]>([]);
  const [events, setEvents] = useState<TimelineEvent[]>([]);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (!memory) return;
    let active = true;
    setLoading(true);
    api
      .getMemoryHistory(memory.memory_id)
      .then((res) => {
        if (!active) return;
        setLineage(res.lineage);
        setEvents(res.events);
      })
      .catch(() => {
        if (!active) return;
        setLineage([memory]);
        setEvents([]);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [memory]);

  if (!memory) return null;

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-black/60 backdrop-blur-sm animate-fade-in">
      <div className="h-full w-full max-w-lg overflow-y-auto border-l border-slate-800 bg-navy-900 p-6 shadow-2xl">
        <div className="flex items-start justify-between gap-3 border-b border-slate-800 pb-4">
          <div>
            <p className="text-xs font-mono text-cyan-400">{memory.memory_id}</p>
            <h3 className="mt-1 text-lg font-bold text-white">
              {memory.entity} · {memory.attribute.replace('_', ' ')}
            </h3>
            <p className="text-base font-semibold text-cyan-300 mt-0.5">{memory.value}</p>
          </div>
          <button
            onClick={onClose}
            className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white transition"
            aria-label="Close memory details"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="mt-5 space-y-5">
          <div className="flex flex-wrap items-center gap-2">
            <StatusBadge status={memory.status} />
            <StatementBadge type={memory.statement_type} />
            <span className="rounded-md bg-slate-800 px-2.5 py-0.5 text-xs text-slate-300">
              Context: {memory.context}
            </span>
            <span className="rounded-md bg-slate-800 px-2.5 py-0.5 text-xs text-slate-300">
              Confidence: {Math.round(memory.confidence * 100)}%
            </span>
          </div>

          <div className="rounded-xl border border-slate-800 bg-navy-950/70 p-4 space-y-2 text-xs">
            <div className="flex items-center gap-2 text-slate-200 font-semibold">
              <ShieldCheck className="w-4 h-4 text-cyan-400" /> Provenance & Temporal Metadata
            </div>
            <div className="grid grid-cols-2 gap-2 text-slate-400 pt-1">
              <div>Source ID: <span className="text-slate-200 font-mono">{memory.source_id}</span></div>
              <div>Source Type: <span className="text-slate-200">{memory.source_type}</span></div>
              <div>Method: <span className="text-slate-200">{memory.extraction_method}</span></div>
              <div>Relationship: <span className="text-slate-200">{memory.relationship}</span></div>
              <div>Valid From: <span className="text-slate-200">{memory.valid_from || 'Not specified'}</span></div>
              <div>Valid To: <span className="text-slate-200">{memory.valid_to || 'Current / Null'}</span></div>
              <div className="col-span-2">
                Recorded At: <span className="text-slate-200">{new Date(memory.recorded_at).toLocaleString()}</span>
              </div>
            </div>
            <div className="pt-2 border-t border-slate-800/80">
              <div className="flex items-center gap-1.5 text-slate-300 font-medium mb-1">
                <FileText className="w-3.5 h-3.5 text-slate-400" /> Source Reference
              </div>
              <p className="rounded-lg bg-slate-900/90 p-2.5 text-slate-300 italic">
                “{memory.source_reference}”
              </p>
            </div>
          </div>

          <div className="rounded-xl border border-slate-800 bg-navy-950/70 p-4">
            <div className="flex items-center gap-2 text-xs font-semibold text-slate-200 mb-3">
              <GitCommit className="w-4 h-4 text-emerald-400" /> Temporal Lineage Chain
            </div>
            {loading ? (
              <p className="text-xs text-slate-400">Loading lineage...</p>
            ) : (
              <div className="space-y-2">
                {lineage.map((item) => (
                  <div
                    key={item.memory_id}
                    className={`rounded-lg border p-2.5 text-xs ${
                      item.memory_id === memory.memory_id
                        ? 'border-cyan-500/40 bg-cyan-500/10'
                        : 'border-slate-800 bg-navy-900/80'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-white">{item.value}</span>
                      <StatusBadge status={item.status} />
                    </div>
                    <p className="text-slate-400 mt-1">
                      {item.memory_id} · valid_from: {item.valid_from || '—'} · valid_to: {item.valid_to || '—'}
                    </p>
                  </div>
                ))}
              </div>
            )}
          </div>

          {events.length > 0 && (
            <div className="rounded-xl border border-slate-800 bg-navy-950/70 p-4">
              <div className="flex items-center gap-2 text-xs font-semibold text-slate-200 mb-3">
                <Clock className="w-4 h-4 text-violet-400" /> Related Lifecycle Events
              </div>
              <div className="space-y-2">
                {events.map((evt) => (
                  <div key={evt.event_id} className="text-xs border-l-2 border-slate-700 pl-3 py-1">
                    <span className="font-semibold uppercase text-cyan-300">{evt.event_type}</span>
                    <p className="text-slate-300 mt-0.5">{evt.summary}</p>
                    <p className="text-slate-500 text-[11px]">{new Date(evt.timestamp).toLocaleString()}</p>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
