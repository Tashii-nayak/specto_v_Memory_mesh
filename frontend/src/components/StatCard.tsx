import React from 'react';
import type { LucideIcon } from 'lucide-react';

interface StatCardProps {
  label: string;
  value: number | string;
  subtitle?: string;
  icon: LucideIcon;
  accent?: 'cyan' | 'emerald' | 'amber' | 'violet' | 'slate' | 'rose';
}

const ACCENTS: Record<NonNullable<StatCardProps['accent']>, string> = {
  cyan: 'from-cyan-500/15 to-blue-500/5 border-cyan-500/25 text-cyan-400',
  emerald: 'from-emerald-500/15 to-teal-500/5 border-emerald-500/25 text-emerald-400',
  amber: 'from-amber-500/15 to-orange-500/5 border-amber-500/25 text-amber-400',
  violet: 'from-violet-500/15 to-indigo-500/5 border-violet-500/25 text-violet-400',
  slate: 'from-slate-500/15 to-slate-700/5 border-slate-600/30 text-slate-300',
  rose: 'from-rose-500/15 to-pink-500/5 border-rose-500/25 text-rose-400',
};

export const StatCard: React.FC<StatCardProps> = ({
  label,
  value,
  subtitle,
  icon: Icon,
  accent = 'cyan',
}) => (
  <div className="group relative overflow-hidden rounded-2xl border border-slate-800/90 bg-navy-900/80 p-5 shadow-lg transition duration-200 hover:border-slate-700 hover:-translate-y-0.5">
    <div className="flex items-start justify-between gap-3">
      <div>
        <p className="text-xs font-medium uppercase tracking-wider text-slate-400">{label}</p>
        <p className="mt-2 text-3xl font-bold tracking-tight text-white">{value}</p>
        {subtitle && <p className="mt-1 text-xs text-slate-400">{subtitle}</p>}
      </div>
      <div
        className={`flex h-11 w-11 items-center justify-center rounded-xl border bg-gradient-to-br ${ACCENTS[accent]}`}
      >
        <Icon className="w-5 h-5" />
      </div>
    </div>
  </div>
);
