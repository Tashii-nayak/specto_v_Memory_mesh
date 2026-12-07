import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import {
  CheckCircle2,
  FlaskConical,
  Loader2,
  Network,
  Play,
  RotateCcw,
  Sparkles,
} from 'lucide-react';
import { useWorkspace } from '../hooks/useWorkspace';
import { api } from '../services/api';
import type { DemoLoadResponse } from '../types/memory';

export const DemoWorkspacePage: React.FC = () => {
  const { setWorkspaceId } = useWorkspace();
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<DemoLoadResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  const handleLoadDemo = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.loadDemo();
      setResult(res);
      setWorkspaceId('demo');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load demo scenario');
    } finally {
      setLoading(false);
    }
  };

  const handleResetDemo = async () => {
    setLoading(true);
    setError(null);
    try {
      await api.resetDemo();
      setResult(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to reset demo workspace');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-6 animate-fade-in">
      <div className="rounded-2xl border border-amber-500/30 bg-gradient-to-br from-amber-500/10 via-navy-900 to-navy-900 p-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="space-y-1">
            <div className="inline-flex items-center gap-2 rounded-full border border-amber-500/40 bg-amber-500/15 px-3 py-1 text-xs font-semibold text-amber-300">
              <FlaskConical className="w-3.5 h-3.5" /> Reproducible Demonstration Mode
            </div>
            <h1 className="text-2xl font-bold text-white pt-1">MemoryMesh Demo Workspace</h1>
            <p className="text-sm text-slate-300 max-w-2xl">
              Execute a deterministic, reproducible end-to-end demonstration inside an isolated{' '}
              <code>demo</code> MongoDB workspace: Google → Microsoft transition, coexisting
              residence/work/skills, an inferred skill, and a pending Server A Python version conflict.
            </p>
          </div>

          <div className="flex flex-wrap gap-3">
            <button
              onClick={handleResetDemo}
              disabled={loading}
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 bg-navy-950 px-4 py-2.5 text-xs font-semibold text-slate-300 hover:text-white disabled:opacity-50 transition"
            >
              <RotateCcw className="w-4 h-4" /> Reset Demo
            </button>
            <button
              onClick={handleLoadDemo}
              disabled={loading}
              className="inline-flex items-center gap-2 rounded-xl bg-amber-400 px-5 py-2.5 text-xs font-bold text-slate-950 hover:bg-amber-300 disabled:opacity-50 transition shadow-lg shadow-amber-500/20"
            >
              {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Play className="w-4 h-4" />}
              Load Reproducible Demonstration
            </button>
          </div>
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-4 text-sm text-rose-200">
          {error}
        </div>
      )}

      {result && (
        <div className="space-y-6 animate-slide-up">
          <div className="rounded-2xl border border-emerald-500/30 bg-navy-900/80 p-5">
            <h2 className="text-base font-semibold text-white flex items-center gap-2 mb-4">
              <CheckCircle2 className="w-5 h-5 text-emerald-400" /> Executed Scenario Steps (Demo Data)
            </h2>
            <div className="grid gap-3 md:grid-cols-2">
              {result.steps.map((s) => (
                <div
                  key={s.step}
                  className="rounded-xl border border-slate-800 bg-navy-950/70 p-3.5 text-xs space-y-1"
                >
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-cyan-300">Step {s.step}</span>
                    <span className="rounded bg-slate-800 px-2 py-0.5 font-mono text-slate-200">
                      {s.decision}
                    </span>
                  </div>
                  <p className="text-slate-200">{s.label}</p>
                </div>
              ))}
            </div>
          </div>

          <div className="rounded-2xl border border-cyan-500/30 bg-navy-900/80 p-5 space-y-3">
            <h2 className="text-base font-semibold text-white flex items-center gap-2">
              <Sparkles className="w-5 h-5 text-cyan-400" /> Temporal Retrieval Verification
            </h2>
            <div className="grid gap-4 md:grid-cols-2">
              {result.verification_queries.map((q, idx) => (
                <div
                  key={idx}
                  className="rounded-xl border border-slate-800 bg-navy-950/80 p-4 text-xs space-y-2"
                >
                  <p className="text-slate-400 font-semibold">Q: {q.question}</p>
                  <p className="text-sm text-emerald-300 font-medium">A: {q.answer}</p>
                </div>
              ))}
            </div>
          </div>

          <div className="flex flex-wrap gap-3">
            <Link
              to="/dashboard"
              className="rounded-xl bg-cyan-500 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-cyan-400 transition"
            >
              Inspect Demo Dashboard & Conflicts
            </Link>
            <Link
              to="/graph"
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 bg-navy-900 px-4 py-2 text-xs font-semibold text-slate-200 hover:border-cyan-400 transition"
            >
              <Network className="w-3.5 h-3.5" /> View Demo Knowledge Graph
            </Link>
            <Link
              to="/timeline"
              className="rounded-xl border border-slate-700 bg-navy-900 px-4 py-2 text-xs font-semibold text-slate-200 hover:border-cyan-400 transition"
            >
              View Demo Timeline
            </Link>
          </div>
        </div>
      )}
    </div>
  );
};
