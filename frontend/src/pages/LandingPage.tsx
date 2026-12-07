import React from 'react';
import { useNavigate } from 'react-router-dom';
import {
  ArrowRight,
  BrainCircuit,
  Clock,
  FlaskConical,
  GitBranch,
  Network,
  ShieldAlert,
  Sparkles,
} from 'lucide-react';
import { useWorkspace } from '../hooks/useWorkspace';

const FEATURES = [
  {
    icon: Sparkles,
    title: 'Gemini Fact Extraction',
    description:
      'Automatically transforms natural conversations into structured entity-attribute-value facts with explicit vs. inferred provenance.',
  },
  {
    icon: ShieldAlert,
    title: 'Hybrid Conflict Detection',
    description:
      'Combines deterministic rules, semantic embeddings, and Gemini reasoning to classify ADD, UPDATE, COEXIST, REJECT, or NEEDS_CONFIRMATION.',
  },
  {
    icon: Clock,
    title: 'Bi-Temporal Reasoning',
    description:
      'Separates real-world validity time from system recorded time—preserving historical truths instead of silently overwriting them.',
  },
  {
    icon: GitBranch,
    title: '7-Node LangGraph Pipeline',
    description:
      'Orchestrates extraction, retrieval, conflict classification, safe updates, and human-in-the-loop confirmation with full execution traces.',
  },
  {
    icon: Network,
    title: 'Interactive Knowledge Graph',
    description:
      'Explore entities, relationships, and temporal supersession chains visually using React Flow with distinct active, historical, disputed, and inferred states.',
  },
  {
    icon: FlaskConical,
    title: 'Reproducible Demo Mode',
    description:
      'Inspect an isolated demo workspace showcasing career transitions, coexisting contexts, and conflict resolution in one click.',
  },
];

export const LandingPage: React.FC = () => {
  const navigate = useNavigate();
  const { setWorkspaceId } = useWorkspace();

  const handleGetStarted = () => {
    setWorkspaceId('default');
    navigate('/dashboard');
  };

  const handleTryDemo = () => {
    setWorkspaceId('demo');
    navigate('/demo');
  };

  return (
    <div className="min-h-screen bg-navy-950 text-slate-100 flex flex-col">
      {/* Top Navbar */}
      <header className="border-b border-slate-800/80 bg-navy-900/60 backdrop-blur-md">
        <div className="max-w-7xl mx-auto px-6 py-4 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-cyan-400 to-indigo-500 text-slate-950 shadow-lg shadow-cyan-500/20">
              <BrainCircuit className="w-5 h-5" />
            </div>
            <span className="text-lg font-bold tracking-tight text-white">MemoryMesh</span>
          </div>
          <div className="flex items-center gap-3">
            <button
              onClick={handleTryDemo}
              className="rounded-xl border border-slate-700 bg-navy-900 px-4 py-2 text-xs font-semibold text-slate-200 hover:border-amber-400/50 hover:text-amber-200 transition"
            >
              Demo Workspace
            </button>
            <button
              onClick={handleGetStarted}
              className="inline-flex items-center gap-1.5 rounded-xl bg-cyan-500 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-cyan-400 transition"
            >
              Get Started <ArrowRight className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>
      </header>

      {/* Hero Section */}
      <main className="flex-1">
        <section className="relative overflow-hidden py-20 px-6">
          <div className="max-w-5xl mx-auto text-center animate-fade-in">
            <div className="inline-flex items-center gap-2 rounded-full border border-cyan-500/30 bg-cyan-500/10 px-4 py-1.5 text-xs font-semibold text-cyan-300 mb-6">
              <Sparkles className="w-3.5 h-3.5" />
              Conflict-Aware Long-Term AI Memory Platform
            </div>

            <h1 className="text-4xl sm:text-6xl font-extrabold tracking-tight text-white leading-tight">
              MemoryMesh
              <span className="block mt-2 bg-gradient-to-r from-cyan-400 via-sky-300 to-indigo-400 bg-clip-text text-transparent">
                Remember intelligently. Resolve contradictions. Understand context.
              </span>
            </h1>

            <p className="mt-6 text-base sm:text-lg text-slate-300 max-w-3xl mx-auto leading-relaxed">
              Modern AI assistants forget or silently overwrite facts when user reality changes.
              MemoryMesh extracts structured facts with Gemini, detects semantic and temporal
              contradictions via LangGraph + FAISS, preserves historical lineage in MongoDB, and
              never mutates disputed truth without human confirmation.
            </p>

            <div className="mt-10 flex flex-wrap items-center justify-center gap-4">
              <button
                onClick={handleGetStarted}
                className="inline-flex items-center gap-2 rounded-2xl bg-gradient-to-r from-cyan-400 to-sky-500 px-7 py-3.5 text-sm font-bold text-slate-950 shadow-xl shadow-cyan-500/20 hover:brightness-110 transition"
              >
                Get Started <ArrowRight className="w-4 h-4" />
              </button>
              <button
                onClick={handleTryDemo}
                className="inline-flex items-center gap-2 rounded-2xl border border-slate-700 bg-navy-900/90 px-6 py-3.5 text-sm font-semibold text-slate-200 hover:border-cyan-500/50 hover:text-white transition"
              >
                <FlaskConical className="w-4 h-4 text-amber-400" /> Launch Demo Scenario
              </button>
            </div>
          </div>
        </section>

        {/* Features Grid */}
        <section className="max-w-6xl mx-auto px-6 pb-24">
          <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
            {FEATURES.map(({ icon: Icon, title, description }) => (
              <div
                key={title}
                className="rounded-2xl border border-slate-800/90 bg-navy-900/75 p-6 transition hover:border-cyan-500/35 hover:-translate-y-0.5"
              >
                <div className="mb-4 flex h-11 w-11 items-center justify-center rounded-xl border border-cyan-500/25 bg-cyan-500/10 text-cyan-400">
                  <Icon className="w-5 h-5" />
                </div>
                <h3 className="text-base font-semibold text-white">{title}</h3>
                <p className="mt-2 text-sm text-slate-400 leading-relaxed">{description}</p>
              </div>
            ))}
          </div>
        </section>
      </main>
    </div>
  );
};
