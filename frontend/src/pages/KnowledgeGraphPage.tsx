import React, { useCallback, useEffect, useState } from 'react';
import {
  Background,
  Controls,
  MarkerType,
  MiniMap,
  ReactFlow,
  type Edge,
  type Node,
} from '@xyflow/react';
import '@xyflow/react/dist/style.css';
import { RefreshCw } from 'lucide-react';
import { MemoryDetailDrawer } from '../components/MemoryDetailDrawer';
import { EmptyState, ErrorState, LoadingState } from '../components/StateViews';
import { useWorkspace } from '../hooks/useWorkspace';
import { api } from '../services/api';
import type { KnowledgeGraphData, MemoryRecord } from '../types/memory';

const FACT_STYLE_BY_STATUS: Record<string, React.CSSProperties> = {
  active: {
    background: '#082f49',
    border: '2px solid #10b981',
    color: '#ecfdf5',
    borderRadius: 14,
    padding: 10,
    fontSize: 12,
    boxShadow: '0 0 18px rgba(16, 185, 129, 0.22)',
  },
  historical: {
    background: '#0f172a',
    border: '2px dashed #64748b',
    color: '#94a3b8',
    borderRadius: 14,
    padding: 10,
    fontSize: 12,
  },
  disputed: {
    background: '#2c1810',
    border: '2px solid #f59e0b',
    color: '#fef3c7',
    borderRadius: 14,
    padding: 10,
    fontSize: 12,
    boxShadow: '0 0 18px rgba(245, 158, 11, 0.25)',
  },
  inferred: {
    background: '#1e1b4b',
    border: '2px dashed #8b5cf6',
    color: '#ede9fe',
    borderRadius: 14,
    padding: 10,
    fontSize: 12,
  },
};

function layoutGraph(data: KnowledgeGraphData): { nodes: Node[]; edges: Edge[] } {
  const entityNodes = data.nodes.filter((n) => n.node_kind === 'entity' && n.id.startsWith('entity::'));
  const factNodes = data.nodes.filter((n) => n.node_kind === 'fact');
  const targetNodes = data.nodes.filter((n) => n.node_kind === 'entity' && n.id.startsWith('target::'));

  const positionedNodes: Node[] = [];

  entityNodes.forEach((n, idx) => {
    positionedNodes.push({
      id: n.id,
      position: { x: 40, y: 60 + idx * 180 },
      data: { label: `${n.label} (${n.entity_type})` },
      style: {
        background: '#0f1932',
        border: '2px solid #38bdf8',
        color: '#f8fafc',
        borderRadius: 14,
        padding: 12,
        fontWeight: 700,
        fontSize: 13,
        minWidth: 165,
      },
    });
  });

  factNodes.forEach((n, idx) => {
    const status = n.status || 'active';
    positionedNodes.push({
      id: n.id,
      position: { x: 340, y: 40 + idx * 125 },
      data: {
        label: `[${status.toUpperCase()}] ${n.label}`,
        memory: n.memory,
      },
      style: {
        ...(FACT_STYLE_BY_STATUS[status] || FACT_STYLE_BY_STATUS.active),
        minWidth: 220,
      },
    });
  });

  targetNodes.forEach((n, idx) => {
    positionedNodes.push({
      id: n.id,
      position: { x: 690, y: 50 + idx * 120 },
      data: { label: `${n.label} (${n.entity_type})` },
      style: {
        background: '#152242',
        border: '1px solid #6366f1',
        color: '#e0e7ff',
        borderRadius: 12,
        padding: 10,
        fontWeight: 600,
        fontSize: 12,
        minWidth: 160,
      },
    });
  });

  const edges: Edge[] = data.edges.map((e) => ({
    id: e.id,
    source: e.source,
    target: e.target,
    label: e.label,
    animated: e.edge_kind === 'replaced_by' || e.status === 'disputed',
    style: {
      stroke:
        e.edge_kind === 'replaced_by'
          ? '#f59e0b'
          : e.status === 'historical'
            ? '#64748b'
            : e.status === 'disputed'
              ? '#f59e0b'
              : '#38bdf8',
      strokeDasharray: e.status === 'historical' || e.edge_kind === 'replaced_by' ? '5 4' : undefined,
      strokeWidth: 1.8,
    },
    labelStyle: { fill: '#cbd5e1', fontSize: 11, fontWeight: 600 },
    labelBgStyle: { fill: '#0a1224', fillOpacity: 0.85 },
    markerEnd: { type: MarkerType.ArrowClosed, color: '#38bdf8' },
  }));

  return { nodes: positionedNodes, edges };
}

export const KnowledgeGraphPage: React.FC = () => {
  const { workspaceId } = useWorkspace();
  const [nodes, setNodes] = useState<Node[]>([]);
  const [edges, setEdges] = useState<Edge[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selectedMemory, setSelectedMemory] = useState<MemoryRecord | null>(null);

  const loadGraph = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.getGraph(workspaceId);
      const layout = layoutGraph(res);
      setNodes(layout.nodes);
      setEdges(layout.edges);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to build knowledge graph');
    } finally {
      setLoading(false);
    }
  }, [workspaceId]);

  useEffect(() => {
    loadGraph();
  }, [loadGraph]);

  return (
    <div className="space-y-5 animate-fade-in">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-white">Knowledge Graph</h1>
          <p className="text-sm text-slate-400 mt-1">
            Interactive React Flow entity-fact graph. Click any memory fact node to inspect source & lineage.
          </p>
        </div>
        <button
          onClick={loadGraph}
          className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 bg-navy-900 px-3.5 py-2 text-xs font-medium text-slate-200 hover:border-slate-500 transition"
        >
          <RefreshCw className="w-3.5 h-3.5" /> Refresh
        </button>
      </div>

      {/* Legend */}
      <div className="flex flex-wrap items-center gap-3 text-xs">
        <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/40 bg-emerald-500/10 px-3 py-1 text-emerald-300">
          <span className="h-2 w-2 rounded-full bg-emerald-400" /> Active Memory
        </span>
        <span className="inline-flex items-center gap-1.5 rounded-full border border-slate-500/40 bg-slate-500/10 px-3 py-1 text-slate-300">
          <span className="h-2 w-2 rounded-full bg-slate-400" /> Historical (Dashed)
        </span>
        <span className="inline-flex items-center gap-1.5 rounded-full border border-amber-500/40 bg-amber-500/10 px-3 py-1 text-amber-300">
          <span className="h-2 w-2 rounded-full bg-amber-400" /> Disputed
        </span>
        <span className="inline-flex items-center gap-1.5 rounded-full border border-violet-500/40 bg-violet-500/10 px-3 py-1 text-violet-300">
          <span className="h-2 w-2 rounded-full bg-violet-400" /> Inferred
        </span>
      </div>

      {loading ? (
        <LoadingState label="Generating interactive knowledge graph..." />
      ) : error ? (
        <ErrorState message={error} onRetry={loadGraph} />
      ) : nodes.length === 0 ? (
        <EmptyState
          title="No graph entities yet"
          description="Add memories in Chat or load the Demo Workspace to visualize entities, relationships, and replacement links."
        />
      ) : (
        <div className="h-[600px] w-full rounded-2xl border border-slate-800 bg-navy-950 overflow-hidden shadow-xl">
          <ReactFlow
            nodes={nodes}
            edges={edges}
            fitView
            onNodeClick={(_event, node) => {
              const mem = node.data?.memory as MemoryRecord | undefined;
              if (mem) setSelectedMemory(mem);
            }}
          >
            <Background color="#1e293b" gap={20} />
            <Controls />
            <MiniMap
              nodeColor="#38bdf8"
              maskColor="rgba(6, 11, 24, 0.75)"
              style={{ background: '#0a1224', border: '1px solid #1e305a' }}
            />
          </ReactFlow>
        </div>
      )}

      <MemoryDetailDrawer memory={selectedMemory} onClose={() => setSelectedMemory(null)} />
    </div>
  );
};
