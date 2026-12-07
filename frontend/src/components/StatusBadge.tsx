import React from 'react';
import type { DecisionType, MemoryStatus, StatementType } from '../types/memory';

const STATUS_STYLES: Record<string, string> = {
  active: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
  historical: 'bg-slate-500/15 text-slate-300 border-slate-500/30',
  disputed: 'bg-amber-500/15 text-amber-300 border-amber-500/40',
  rejected: 'bg-rose-500/15 text-rose-300 border-rose-500/30',
  inferred: 'bg-violet-500/15 text-violet-300 border-violet-500/30',
};

const DECISION_STYLES: Record<DecisionType, string> = {
  ADD: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
  UPDATE: 'bg-cyan-500/15 text-cyan-300 border-cyan-500/30',
  COEXIST: 'bg-indigo-500/15 text-indigo-300 border-indigo-500/30',
  REJECT: 'bg-rose-500/15 text-rose-300 border-rose-500/30',
  NEEDS_CONFIRMATION: 'bg-amber-500/15 text-amber-300 border-amber-500/40',
};

export const StatusBadge: React.FC<{ status: MemoryStatus | string }> = ({ status }) => (
  <span
    className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-semibold uppercase tracking-wide ${
      STATUS_STYLES[status] || STATUS_STYLES.active
    }`}
  >
    <span className="h-1.5 w-1.5 rounded-full bg-current" />
    {status}
  </span>
);

export const DecisionBadge: React.FC<{ decision: DecisionType }> = ({ decision }) => (
  <span
    className={`inline-flex items-center rounded-md border px-2 py-0.5 text-[11px] font-semibold tracking-wide ${
      DECISION_STYLES[decision]
    }`}
  >
    {decision}
  </span>
);

export const StatementBadge: React.FC<{ type: StatementType | string }> = ({ type }) => (
  <span
    className={`inline-flex items-center rounded-md border px-2 py-0.5 text-[11px] font-medium ${
      type === 'inferred'
        ? 'bg-violet-500/15 text-violet-300 border-violet-500/30'
        : 'bg-sky-500/10 text-sky-300 border-sky-500/25'
    }`}
  >
    {type}
  </span>
);
