import React, { useCallback, useEffect, useState } from 'react';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { Activity, Archive, CheckCircle2, Database, RefreshCw, ShieldAlert } from 'lucide-react';
import { StatCard } from '../components/StatCard';
import { EmptyState, ErrorState, LoadingState } from '../components/StateViews';
import { useWorkspace } from '../hooks/useWorkspace';
import { api } from '../services/api';
import type { AnalyticsData } from '../types/memory';

const PIE_COLORS = ['#06b6d4', '#8b5cf6', '#10b981', '#f59e0b', '#6366f1'];

export const AnalyticsPage: React.FC = () => {
  const { workspaceId } = useWorkspace();
  const [data, setData] = useState<AnalyticsData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadAnalytics = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.getAnalytics(workspaceId);
      setData(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load analytics');
    } finally {
      setLoading(false);
    }
  }, [workspaceId]);

  useEffect(() => {
    loadAnalytics();
  }, [loadAnalytics]);

  if (loading) return <LoadingState label="Computing live MongoDB analytics..." />;
  if (error) return <ErrorState message={error} onRetry={loadAnalytics} />;
  if (!data) return null;

  const decisionChartData = Object.entries(data.decision_counts).map(([name, count]) => ({
    name,
    count,
  }));

  return (
    <div className="space-y-6 animate-fade-in">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-white">Memory Analytics</h1>
          <p className="text-sm text-slate-400 mt-1">
            Live MongoDB metrics for memory status, conflict resolutions, sources, and update activity
          </p>
        </div>
        <button
          onClick={loadAnalytics}
          className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 bg-navy-900 px-3.5 py-2 text-xs font-medium text-slate-200 hover:border-slate-500 transition"
        >
          <RefreshCw className="w-3.5 h-3.5" /> Refresh
        </button>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
        <StatCard label="Total Memories" value={data.total_memories} icon={Database} accent="cyan" />
        <StatCard label="Current Active" value={data.active_memories} icon={CheckCircle2} accent="emerald" />
        <StatCard label="Historical" value={data.historical_memories} icon={Archive} accent="slate" />
        <StatCard
          label="Pending Conflicts"
          value={data.pending_conflicts}
          subtitle={`${data.resolved_conflicts} resolved`}
          icon={ShieldAlert}
          accent="amber"
        />
        <StatCard label="Memory Updates" value={data.memory_updates} icon={Activity} accent="violet" />
      </div>

      {data.total_memories === 0 ? (
        <EmptyState
          title="No analytics data recorded yet"
          description="Real statistics appear automatically once memories are stored in MongoDB."
        />
      ) : (
        <div className="grid gap-6 lg:grid-cols-2">
          {/* Activity Over Time */}
          <div className="rounded-2xl border border-slate-800 bg-navy-900/80 p-5">
            <h2 className="text-sm font-semibold text-white mb-4">Memory Activity Over Time</h2>
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={data.activity_over_time}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="date" stroke="#94a3b8" fontSize={11} />
                  <YAxis stroke="#94a3b8" fontSize={11} allowDecimals={false} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: '#0a1224',
                      border: '1px solid #1e305a',
                      borderRadius: 12,
                      fontSize: 12,
                    }}
                  />
                  <Area type="monotone" dataKey="created" stroke="#10b981" fill="#10b98133" name="Created" />
                  <Area type="monotone" dataKey="updated" stroke="#06b6d4" fill="#06b6d433" name="Updated" />
                  <Area type="monotone" dataKey="conflicts" stroke="#f59e0b" fill="#f59e0b33" name="Conflicts" />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          </div>

          {/* Decision Breakdown */}
          <div className="rounded-2xl border border-slate-800 bg-navy-900/80 p-5">
            <h2 className="text-sm font-semibold text-white mb-4">Conflict & Decision Classification Counts</h2>
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={decisionChartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="name" stroke="#94a3b8" fontSize={11} />
                  <YAxis stroke="#94a3b8" fontSize={11} allowDecimals={false} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: '#0a1224',
                      border: '1px solid #1e305a',
                      borderRadius: 12,
                      fontSize: 12,
                    }}
                  />
                  <Bar dataKey="count" fill="#38bdf8" radius={[8, 8, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          {/* Source Distribution */}
          <div className="rounded-2xl border border-slate-800 bg-navy-900/80 p-5">
            <h2 className="text-sm font-semibold text-white mb-4">Source Distribution</h2>
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={data.source_distribution}
                    dataKey="count"
                    nameKey="source_type"
                    cx="50%"
                    cy="50%"
                    outerRadius={85}
                    label={({ source_type, count }) => `${source_type} (${count})`}
                  >
                    {data.source_distribution.map((_entry, index) => (
                      <Cell key={`cell-${index}`} fill={PIE_COLORS[index % PIE_COLORS.length]} />
                    ))}
                  </Pie>
                  <Tooltip
                    contentStyle={{
                      backgroundColor: '#0a1224',
                      border: '1px solid #1e305a',
                      borderRadius: 12,
                      fontSize: 12,
                    }}
                  />
                </PieChart>
              </ResponsiveContainer>
            </div>
          </div>

          {/* Memory Status Breakdown */}
          <div className="rounded-2xl border border-slate-800 bg-navy-900/80 p-5">
            <h2 className="text-sm font-semibold text-white mb-4">Status Distribution</h2>
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data.status_breakdown} layout="vertical">
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis type="number" stroke="#94a3b8" fontSize={11} allowDecimals={false} />
                  <YAxis type="category" dataKey="status" stroke="#94a3b8" fontSize={12} width={85} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: '#0a1224',
                      border: '1px solid #1e305a',
                      borderRadius: 12,
                      fontSize: 12,
                    }}
                  />
                  <Bar dataKey="count" fill="#8b5cf6" radius={[0, 8, 8, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
