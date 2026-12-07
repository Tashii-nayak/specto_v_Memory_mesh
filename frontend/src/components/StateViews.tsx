import React from 'react';
import { AlertTriangle, Database, Inbox, Loader2, RefreshCw } from 'lucide-react';

export const LoadingState: React.FC<{ label?: string }> = ({ label = 'Loading memory state...' }) => (
  <div className="flex flex-col items-center justify-center py-16 text-slate-400 animate-fade-in">
    <Loader2 className="w-8 h-8 text-cyan-400 animate-spin mb-3" />
    <p className="text-sm font-medium">{label}</p>
  </div>
);

export const ErrorState: React.FC<{ message: string; onRetry?: () => void }> = ({ message, onRetry }) => (
  <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-6 text-rose-200 animate-fade-in">
    <div className="flex items-start gap-3">
      <AlertTriangle className="w-5 h-5 text-rose-400 shrink-0 mt-0.5" />
      <div className="flex-1">
        <h3 className="text-sm font-semibold text-rose-100">Unable to load data</h3>
        <p className="text-sm text-rose-200/80 mt-1">{message}</p>
        {onRetry && (
          <button
            onClick={onRetry}
            className="mt-3 inline-flex items-center gap-1.5 rounded-lg bg-rose-500/20 hover:bg-rose-500/30 border border-rose-500/40 px-3 py-1.5 text-xs font-medium text-rose-100 transition"
          >
            <RefreshCw className="w-3.5 h-3.5" /> Retry
          </button>
        )}
      </div>
    </div>
  </div>
);

export const EmptyState: React.FC<{
  title: string;
  description: string;
  action?: React.ReactNode;
}> = ({ title, description, action }) => (
  <div className="rounded-2xl border border-dashed border-slate-700/80 bg-navy-900/50 p-10 text-center animate-fade-in">
    <div className="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-xl bg-slate-800/80 text-cyan-400">
      <Inbox className="w-6 h-6" />
    </div>
    <h3 className="text-base font-semibold text-slate-100">{title}</h3>
    <p className="mt-1 text-sm text-slate-400 max-w-md mx-auto">{description}</p>
    {action && <div className="mt-5">{action}</div>}
  </div>
);

export const DemoBanner: React.FC<{ onSwitchLive: () => void }> = ({ onSwitchLive }) => (
  <div className="mb-5 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-amber-500/30 bg-amber-500/10 px-4 py-2.5 text-xs text-amber-200">
    <div className="flex items-center gap-2">
      <Database className="w-4 h-4 text-amber-400" />
      <span>
        <strong>Demo Data Mode Active:</strong> Viewing isolated <code>demo</code> workspace records. Live user workspace is unaffected.
      </span>
    </div>
    <button
      onClick={onSwitchLive}
      className="rounded-lg border border-amber-400/40 bg-amber-400/15 px-2.5 py-1 font-medium text-amber-100 hover:bg-amber-400/25 transition"
    >
      Switch to Live Workspace
    </button>
  </div>
);
