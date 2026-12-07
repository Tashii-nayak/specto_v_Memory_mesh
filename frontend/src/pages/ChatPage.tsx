import React, { useCallback, useEffect, useState } from 'react';
import {
  AlertTriangle,
  Bot,
  CheckCircle2,
  GitMerge,
  Loader2,
  Send,
  Sparkles,
  User,
  Workflow,
  XCircle,
} from 'lucide-react';
import { DecisionBadge, StatementBadge } from '../components/StatusBadge';
import { useWorkspace } from '../hooks/useWorkspace';
import { api } from '../services/api';
import type {
  ChatHistoryItem,
  ChatResponse,
  ConflictRecord,
  ExtractedFact,
  FactProcessResult,
  MemoryRecord,
  WorkflowTraceStep,
} from '../types/memory';

interface LiveTurn {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  extractedFacts?: ExtractedFact[];
  decisions?: FactProcessResult[];
  pendingConfirmations?: ConflictRecord[];
  supportingMemories?: MemoryRecord[];
  workflowTrace?: WorkflowTraceStep[];
  warning?: string | null;
  createdAt: string;
}

const SAMPLE_PROMPTS = [
  'I joined Google in January 2026 as a software engineer.',
  'I left Google and joined Microsoft in April 2026.',
  'Where do I currently work?',
  'Where did I previously work?',
  'Server A uses Python 3.12.',
];

export const ChatPage: React.FC = () => {
  const { workspaceId } = useWorkspace();
  const [mode, setMode] = useState<'workflow' | 'extract'>('workflow');
  const [input, setInput] = useState('');
  const [turns, setTurns] = useState<LiveTurn[]>([]);
  const [loadingHistory, setLoadingHistory] = useState(true);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [extractResult, setExtractResult] = useState<{
    facts: ExtractedFact[];
    saved: MemoryRecord[];
  } | null>(null);

  const loadHistory = useCallback(async () => {
    setLoadingHistory(true);
    try {
      const history: ChatHistoryItem[] = await api.getChatHistory(workspaceId);
      setTurns(
        history.map((h) => ({
          id: h.message_id,
          role: h.role,
          content: h.content,
          extractedFacts: h.extracted_facts,
          workflowTrace: h.workflow_trace,
          createdAt: h.created_at,
        }))
      );
    } catch {
      // Keep chat usable even if history fetch fails momentarily
    } finally {
      setLoadingHistory(false);
    }
  }, [workspaceId]);

  useEffect(() => {
    loadHistory();
  }, [loadHistory]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const message = input.trim();
    if (!message || sending) return;

    setSending(true);
    setError(null);
    setExtractResult(null);

    if (mode === 'extract') {
      try {
        const res = await api.extractMemories(message, workspaceId, true);
        setExtractResult({ facts: res.facts, saved: res.saved_memories });
        setInput('');
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Extraction failed');
      } finally {
        setSending(false);
      }
      return;
    }

    const tempUserId = `local_${Date.now()}`;
    setTurns((prev) => [
      ...prev,
      {
        id: tempUserId,
        role: 'user',
        content: message,
        createdAt: new Date().toISOString(),
      },
    ]);
    setInput('');

    try {
      const res: ChatResponse = await api.sendChatMessage(message, workspaceId);
      setTurns((prev) => [
        ...prev,
        {
          id: res.message_id,
          role: 'assistant',
          content: res.assistant_response,
          extractedFacts: res.extracted_facts,
          decisions: res.decisions,
          pendingConfirmations: res.pending_confirmations,
          supportingMemories: res.supporting_memories,
          workflowTrace: res.workflow_trace,
          warning: res.warning,
          createdAt: res.created_at,
        },
      ]);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Chat workflow failed');
    } finally {
      setSending(false);
    }
  };

  const handleInlineResolve = async (
    conflictId: string,
    action: 'approve_update' | 'approve_coexist' | 'reject'
  ) => {
    try {
      const res = await api.resolveConflict(conflictId, action, workspaceId);
      setTurns((prev) => [
        ...prev,
        {
          id: `resolve_${Date.now()}`,
          role: 'assistant',
          content: res.message,
          createdAt: new Date().toISOString(),
        },
      ]);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to resolve conflict');
    }
  };

  return (
    <div className="space-y-5 animate-fade-in">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-white">
            Conflict-Aware Memory Chat
          </h1>
          <p className="text-sm text-slate-400 mt-1">
            LangGraph 7-node workflow & Gemini structured fact extraction
          </p>
        </div>

        <div className="inline-flex rounded-xl border border-slate-800 bg-navy-900 p-1 text-xs">
          <button
            onClick={() => setMode('workflow')}
            className={`rounded-lg px-3 py-1.5 font-semibold transition ${
              mode === 'workflow'
                ? 'bg-cyan-500 text-slate-950'
                : 'text-slate-400 hover:text-white'
            }`}
          >
            Full LangGraph Chat
          </button>
          <button
            onClick={() => setMode('extract')}
            className={`rounded-lg px-3 py-1.5 font-semibold transition ${
              mode === 'extract'
                ? 'bg-indigo-500 text-white'
                : 'text-slate-400 hover:text-white'
            }`}
          >
            Extract Only (Gemini)
          </button>
        </div>
      </div>

      {/* Quick Prompts */}
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-xs text-slate-400 mr-1">Try:</span>
        {SAMPLE_PROMPTS.map((sample) => (
          <button
            key={sample}
            type="button"
            onClick={() => setInput(sample)}
            className="rounded-full border border-slate-700/80 bg-navy-900/90 px-3 py-1 text-xs text-slate-300 hover:border-cyan-500/40 hover:text-cyan-200 transition"
          >
            {sample}
          </button>
        ))}
      </div>

      {error && (
        <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-3.5 text-xs text-rose-200 flex items-center gap-2">
          <AlertTriangle className="w-4 h-4 text-rose-400 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* Extract-Only Result Card */}
      {extractResult && (
        <div className="rounded-2xl border border-indigo-500/30 bg-navy-900/90 p-5 space-y-3 animate-slide-up">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-indigo-200 flex items-center gap-2">
              <Sparkles className="w-4 h-4 text-indigo-400" /> Gemini Extraction Result (Saved to MongoDB)
            </h2>
            <span className="text-xs text-slate-400">
              {extractResult.facts.length} fact(s) extracted
            </span>
          </div>
          {extractResult.facts.length === 0 ? (
            <p className="text-xs text-slate-400">No declarative facts found in message.</p>
          ) : (
            <div className="grid gap-3 sm:grid-cols-2">
              {extractResult.facts.map((fact, idx) => (
                <div
                  key={idx}
                  className="rounded-xl border border-slate-800 bg-navy-950/80 p-3.5 text-xs space-y-1.5"
                >
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-white">
                      {fact.entity} · {fact.attribute}
                    </span>
                    <StatementBadge type={fact.statement_type} />
                  </div>
                  <p className="text-sm font-bold text-cyan-300">{fact.value}</p>
                  <p className="text-slate-400">
                    Context: {fact.context} · Source: {fact.source_type} · Confidence:{' '}
                    {Math.round(fact.confidence * 100)}%
                  </p>
                  {(fact.valid_from || fact.valid_to) && (
                    <p className="text-slate-400">
                      Valid: {fact.valid_from || '—'} → {fact.valid_to || 'present'}
                    </p>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Chat Conversation Container */}
      <div className="rounded-2xl border border-slate-800 bg-navy-900/75 flex flex-col min-h-[480px] max-h-[65vh]">
        <div className="flex-1 overflow-y-auto p-5 space-y-4">
          {loadingHistory ? (
            <div className="flex items-center justify-center py-12 text-slate-400 text-sm">
              <Loader2 className="w-4 h-4 animate-spin mr-2 text-cyan-400" /> Loading chat history...
            </div>
          ) : turns.length === 0 ? (
            <div className="py-16 text-center text-slate-400 text-sm">
              <Bot className="w-10 h-10 text-cyan-400/70 mx-auto mb-3" />
              <p className="font-medium text-slate-200">MemoryMesh Assistant Ready</p>
              <p className="text-xs text-slate-400 mt-1 max-w-md mx-auto">
                Share facts or ask present/past-tense questions. MemoryMesh extracts facts, checks
                contradictions, preserves history, and cites supporting memory IDs.
              </p>
            </div>
          ) : (
            turns.map((turn) => (
              <div
                key={turn.id}
                className={`flex gap-3 ${turn.role === 'user' ? 'justify-end' : 'justify-start'}`}
              >
                {turn.role === 'assistant' && (
                  <div className="h-8 w-8 rounded-xl bg-cyan-500/15 border border-cyan-500/30 flex items-center justify-center text-cyan-400 shrink-0 mt-1">
                    <Bot className="w-4 h-4" />
                  </div>
                )}
                <div
                  className={`max-w-3xl rounded-2xl p-4 space-y-3 text-sm ${
                    turn.role === 'user'
                      ? 'bg-cyan-500/15 border border-cyan-500/30 text-slate-100'
                      : 'bg-navy-950/85 border border-slate-800 text-slate-200'
                  }`}
                >
                  <p className="leading-relaxed whitespace-pre-wrap">{turn.content}</p>

                  {turn.warning && (
                    <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-xs text-amber-200">
                      {turn.warning}
                    </div>
                  )}

                  {/* Decisions / Memory Update Notifications */}
                  {turn.decisions && turn.decisions.length > 0 && (
                    <div className="space-y-2 border-t border-slate-800/80 pt-2.5">
                      <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                        Memory Decisions
                      </p>
                      {turn.decisions.map((d, i) => (
                        <div
                          key={i}
                          className="rounded-xl border border-slate-800 bg-navy-900/90 p-2.5 text-xs space-y-1"
                        >
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <span className="font-semibold text-white">
                              {d.fact.entity} · {d.fact.attribute} ={' '}
                              <span className="text-cyan-300">{d.fact.value}</span>
                            </span>
                            <div className="flex items-center gap-1.5">
                              <StatementBadge type={d.fact.statement_type} />
                              <DecisionBadge decision={d.decision} />
                            </div>
                          </div>
                          <p className="text-slate-400">{d.reason}</p>
                        </div>
                      ))}
                    </div>
                  )}

                  {/* Inline Confirmation Controls */}
                  {turn.pendingConfirmations && turn.pendingConfirmations.length > 0 && (
                    <div className="space-y-2 border-t border-amber-500/30 pt-2.5">
                      {turn.pendingConfirmations.map((cfl) => (
                        <div
                          key={cfl.conflict_id}
                          className="rounded-xl border border-amber-500/40 bg-amber-500/10 p-3 text-xs space-y-2"
                        >
                          <p className="font-semibold text-amber-200">
                            Confirmation Required ({cfl.conflict_id})
                          </p>
                          <p className="text-slate-200">{cfl.reason}</p>
                          <div className="flex flex-wrap gap-2">
                            <button
                              onClick={() => handleInlineResolve(cfl.conflict_id, 'approve_update')}
                              className="inline-flex items-center gap-1 rounded-lg bg-cyan-500 px-2.5 py-1 font-semibold text-slate-950 hover:bg-cyan-400"
                            >
                              <CheckCircle2 className="w-3.5 h-3.5" /> Approve Update
                            </button>
                            <button
                              onClick={() => handleInlineResolve(cfl.conflict_id, 'approve_coexist')}
                              className="inline-flex items-center gap-1 rounded-lg border border-indigo-400/40 bg-indigo-500/20 px-2.5 py-1 text-indigo-200 hover:bg-indigo-500/30"
                            >
                              <GitMerge className="w-3.5 h-3.5" /> Coexist
                            </button>
                            <button
                              onClick={() => handleInlineResolve(cfl.conflict_id, 'reject')}
                              className="inline-flex items-center gap-1 rounded-lg border border-rose-400/40 bg-rose-500/20 px-2.5 py-1 text-rose-200 hover:bg-rose-500/30"
                            >
                              <XCircle className="w-3.5 h-3.5" /> Reject
                            </button>
                          </div>
                        </div>
                      ))}
                    </div>
                  )}

                  {/* Supporting Memory References */}
                  {turn.supportingMemories && turn.supportingMemories.length > 0 && (
                    <div className="flex flex-wrap items-center gap-1.5 pt-1 text-[11px] text-slate-400">
                      <span>Sources:</span>
                      {turn.supportingMemories.slice(0, 4).map((m) => (
                        <span
                          key={m.memory_id}
                          className="rounded-md border border-slate-700 bg-slate-900 px-2 py-0.5 font-mono text-slate-300"
                        >
                          {m.memory_id} ({m.status})
                        </span>
                      ))}
                    </div>
                  )}

                  {/* LangGraph Execution Trace */}
                  {turn.workflowTrace && turn.workflowTrace.length > 0 && (
                    <details className="text-[11px] text-slate-400 pt-1">
                      <summary className="cursor-pointer inline-flex items-center gap-1 text-slate-400 hover:text-cyan-300">
                        <Workflow className="w-3.5 h-3.5" /> LangGraph Trace ({turn.workflowTrace.length} nodes)
                      </summary>
                      <div className="mt-2 space-y-1 pl-2 border-l border-slate-800">
                        {turn.workflowTrace.map((step, idx) => (
                          <div key={idx}>
                            <span className="font-mono text-cyan-300">{step.node}</span>: {step.detail}
                          </div>
                        ))}
                      </div>
                    </details>
                  )}
                </div>
                {turn.role === 'user' && (
                  <div className="h-8 w-8 rounded-xl bg-indigo-500/20 border border-indigo-500/30 flex items-center justify-center text-indigo-300 shrink-0 mt-1">
                    <User className="w-4 h-4" />
                  </div>
                )}
              </div>
            ))
          )}
        </div>

        {/* Input Form */}
        <form onSubmit={handleSubmit} className="border-t border-slate-800 p-4 flex gap-3">
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder={
              mode === 'workflow'
                ? 'Share a fact or ask a question (e.g., "Where do I currently work?")...'
                : 'Enter a sentence to test Gemini structured extraction...'
            }
            className="flex-1 rounded-xl border border-slate-700 bg-navy-950 px-4 py-2.5 text-sm text-white placeholder-slate-500 focus:border-cyan-500 focus:outline-none"
          />
          <button
            type="submit"
            disabled={sending || !input.trim()}
            className="inline-flex items-center gap-2 rounded-xl bg-cyan-500 px-5 py-2.5 text-sm font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-50 transition"
          >
            {sending ? <Loader2 className="w-4 h-4 animate-spin" /> : <Send className="w-4 h-4" />}
            <span>{mode === 'workflow' ? 'Send' : 'Extract'}</span>
          </button>
        </form>
      </div>
    </div>
  );
};
