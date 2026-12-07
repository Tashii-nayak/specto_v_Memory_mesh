import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Activity,
  Archive,
  CheckCircle2,
  Database,
  FlaskConical,
  MessageSquareText,
  RefreshCw,
  ShieldAlert,
} from 'lucide-react';
import { ConflictResolutionPanel } from '../components/ConflictResolutionPanel';
import { StatCard } from '../components/StatCard';
import { EmptyState, ErrorState, LoadingState } from '../components/StateViews';
import { useWorkspace } from '../hooks/useWorkspace';
import { api } from '../services/api';
import type { ConflictRecord, DashboardStats } from '../types/memory';

export const DashboardPage: React.FC = () => {
  const { workspaceId, isDemo } = useWorkspace();
  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [conflicts, setConflicts] = useState<ConflictRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [statsRes, conflictsRes] = await Promise.all([
        api.getDashboardStats(workspaceId),
        api.getConflicts(workspaceId, 'pending'),
      ]);
      setStats(statsRes);
      setConflicts(conflictsRes);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load dashboard metrics');
    } finally {
      setLoading(false);
    }
  }, [workspaceId]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  if (loading) return <LoadingState label="Loading dashboard metrics from MongoDB..." />;
  if (error) return <ErrorState message={error} onRetry={loadData} />;
  if (!stats) return null;

  return (
    <div className="space-y-6 animate-fade-in">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-white">
            Memory Operations Dashboard
          </h1>
          <p className="text-sm text-slate-400 mt-1">
            Real-time memory state, conflict detection, and temporal update activity{' '}
            {isDemo ? '(Demo Workspace)' : '(Live Workspace)'}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={loadData}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 bg-navy-900 px-3.5 py-2 text-xs font-medium text-slate-200 hover:border-slate-500 transition"
          >
            <RefreshCw className="w-3.5 h-3.5" /> Refresh
          </button>
          <Link
            to="/chat"
            className="inline-flex items-center gap-1.5 rounded-xl bg-cyan-500 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-cyan-400 transition"
          >
            <MessageSquareText className="w-3.5 h-3.5" /> Open Memory Chat
          </Link>
        </div>
      </div>

      {/* KPI Grid */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
        <StatCard
          label="Total Memories"
          value={stats.total_memories}
          subtitle={`${stats.inferred_memories} inferred`}
          icon={Database}
          accent="cyan"
        />
        <StatCard
          label="Active Memories"
          value={stats.active_memories}
          subtitle="Currently valid"
          icon={CheckCircle2}
          accent="emerald"
        />
        <StatCard
          label="Historical"
          value={stats.historical_memories}
          subtitle="Preserved lineage"
          icon={Archive}
          accent="slate"
        />
        <StatCard
          label="Conflicts Detected"
          value={stats.conflicts_detected}
          subtitle={`${stats.pending_conflicts} pending review`}
          icon={ShieldAlert}
          accent="amber"
        />
        <StatCard
          label="Memory Updates"
          value={stats.memory_updates}
          subtitle={`${stats.resolved_conflicts} resolved conflicts`}
          icon={Activity}
          accent="violet"
        />
      </div>

      {stats.total_memories === 0 ? (
        <EmptyState
          title="No memories stored in this workspace yet"
          description="Start chatting to extract facts with Gemini, or load the reproducible Demo Workspace to inspect career updates, coexisting facts, and conflict resolution."
          action={
            <div className="flex flex-wrap justify-center gap-3">
              <Link
                to="/chat"
                className="rounded-xl bg-cyan-500 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-cyan-400 transition"
              >
                Go to Memory Chat
              </Link>
              <Link
                to="/demo"
                className="inline-flex items-center gap-1.5 rounded-xl border border-amber-500/40 bg-amber-500/10 px-4 py-2 text-xs font-semibold text-amber-200 hover:bg-amber-500/20 transition"
              >
                <FlaskConical className="w-3.5 h-3.5" /> Load Demo Scenario
              </Link>
            </div>
          }
        />
      ) : (
        <div className="grid gap-6 lg:grid-cols-3">
          {/* Conflict Resolution Panel */}
          <div className="lg:col-span-2">
            <ConflictResolutionPanel
              conflicts={conflicts}
              workspaceId={workspaceId}
              onResolved={loadData}
            />
          </div>

          {/* Recent Memory Events */}
          <div className="rounded-2xl border border-slate-800 bg-navy-900/80 p-5">
            <div className="flex items-center justify-between mb-4">
              <h2 className="text-base font-semibold text-white">Recent Memory Events</h2>
              <Link to="/timeline" className="text-xs font-medium text-cyan-400 hover:text-cyan-300">
                Full Timeline →
              </Link>
            </div>

            {stats.recent_events.length === 0 ? (
              <p className="text-sm text-slate-400">No recent events recorded.</p>
            ) : (
              <div className="space-y-3 max-h-[420px] overflow-y-auto pr-1">
                {stats.recent_events.map((evt) => (
                  <div
                    key={evt.event_id}
                    className="rounded-xl border border-slate-800/80 bg-navy-950/70 p-3 text-xs space-y-1"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="rounded bg-cyan-500/15 px-2 py-0.5 text-[10px] font-semibold uppercase text-cyan-300">
                        {evt.event_type}
                      </span>
                      <span className="text-slate-500 text-[11px]">
                        {new Date(evt.timestamp).toLocaleTimeString()}
                      </span>
                    </div>
                    <p className="text-slate-200 leading-snug">{evt.summary}</p>
                    <p className="text-slate-500 text-[11px]">Source: {evt.source_type}</p>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
