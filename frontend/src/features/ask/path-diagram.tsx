"use client";

import {
  BaseEdge,
  EdgeLabelRenderer,
  Handle,
  Position,
  ReactFlow,
  getSmoothStepPath,
  type Edge,
  type EdgeProps,
  type Node,
  type NodeProps,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { useMemo } from "react";

import { NODE_COLOR, NODE_TYPE_LABEL } from "@/domain/labels";
import type { GraphNodeType, RetrievalAnswer } from "@/domain/types";

type PathNodeData = { label: string; type: GraphNodeType };
type PathEdgeData = { label: string; citationNumber: number; citationId: string | null; onOpen: (citationId: string) => void };

const NODE_WIDTH = 168;
const COLUMN_GAP = 184;
const RANK_GAP = 96;

function PathNode({ data }: NodeProps<Node<PathNodeData>>) {
  return (
    <div className="rounded-xl bg-surface px-3 py-2 shadow-[var(--shadow-card)] ring-1 ring-line" style={{ width: NODE_WIDTH }}>
      <Handle type="target" position={Position.Top} className="!size-1.5 !border-0 !bg-line-strong" />
      <p className="flex items-center gap-1.5 text-[0.625rem] font-semibold text-ink-subtle">
        <span className="size-2 rounded-full" style={{ background: NODE_COLOR[data.type] }} aria-hidden />
        {NODE_TYPE_LABEL[data.type]}
      </p>
      <p className="mt-0.5 truncate text-[0.8125rem] font-semibold text-ink" title={data.label}>{data.label}</p>
      <Handle type="source" position={Position.Bottom} className="!size-1.5 !border-0 !bg-line-strong" />
    </div>
  );
}

function PathEdge({ id, sourceX, sourceY, targetX, targetY, sourcePosition, targetPosition, data }: EdgeProps<Edge<PathEdgeData>>) {
  const [path, labelX, labelY] = getSmoothStepPath({ sourceX, sourceY, targetX, targetY, sourcePosition, targetPosition, borderRadius: 10 });
  return (
    <>
      <BaseEdge id={id} path={path} style={{ stroke: "var(--color-line-strong)", strokeWidth: 1.5 }} />
      {data && (
        <EdgeLabelRenderer>
          <div className="nodrag nopan pointer-events-auto absolute" style={{ transform: `translate(-50%, -50%) translate(${labelX}px, ${labelY}px)` }}>
            {data.citationId ? (
              <button
                type="button"
                onClick={() => data.onOpen(data.citationId as string)}
                className="rounded-full bg-surface px-2 py-0.5 text-[0.6875rem] font-semibold text-ink-muted ring-1 ring-line transition-colors hover:bg-primary hover:text-white hover:ring-primary"
                aria-label={`${data.label} — 근거 ${data.citationNumber} 열기`}
              >
                {data.label} <span className="tabular">[{data.citationNumber}]</span>
              </button>
            ) : (
              <span className="rounded-full bg-sunken px-2 py-0.5 text-[0.6875rem] font-semibold text-ink-muted">{data.label}</span>
            )}
          </div>
        </EdgeLabelRenderer>
      )}
    </>
  );
}

const nodeTypes = { path: PathNode };
const edgeTypes = { path: PathEdge };

/**
 * 답변의 관계 경로들을 하나의 그림으로 합친다. 같은 노드는 한 번만 그리고,
 * 각 노드는 경로에서 앞선 노드보다 한 층 아래에 둔다(최장 경로 기준 층 나누기).
 */
export function PathDiagram({ answer, onOpenEvidence }: { answer: RetrievalAnswer; onOpenEvidence: (citationId: string) => void }) {
  const { nodes, edges, height } = useMemo(() => {
    const nodeInfo = new Map<string, PathNodeData>();
    const edgeMap = new Map<string, { source: string; target: string; label: string; citationId: string | null }>();
    for (const path of answer.paths) {
      path.nodes.forEach((node) => nodeInfo.set(node.id, { label: node.label, type: node.type }));
      path.edges.forEach((edge, index) => {
        const source = path.nodes[index].id;
        const target = path.nodes[index + 1].id;
        edgeMap.set(`${source}>${target}`, { source, target, label: edge.label, citationId: edge.citationId });
      });
    }

    const rank = new Map<string, number>([...nodeInfo.keys()].map((id) => [id, 0]));
    for (let round = 0; round < nodeInfo.size; round += 1) {
      let changed = false;
      for (const edge of edgeMap.values()) {
        const next = (rank.get(edge.source) ?? 0) + 1;
        if (next > (rank.get(edge.target) ?? 0)) {
          rank.set(edge.target, next);
          changed = true;
        }
      }
      if (!changed) break;
    }

    const columns = new Map<number, string[]>();
    for (const [id, value] of rank) columns.set(value, [...(columns.get(value) ?? []), id]);
    const rankCount = Math.max(1, ...[...columns.keys()].map((rankValue) => rankValue + 1));

    // 위에서 아래로: 같은 층의 노드는 가로로 가운데 맞춰 놓는다.
    const flowNodes: Node<PathNodeData>[] = [];
    for (const [rankValue, ids] of columns) {
      ids.forEach((id, index) => {
        const x = (index - (ids.length - 1) / 2) * COLUMN_GAP - NODE_WIDTH / 2;
        flowNodes.push({ id, type: "path", position: { x, y: rankValue * RANK_GAP }, data: nodeInfo.get(id) as PathNodeData, draggable: false, selectable: false });
      });
    }
    const flowEdges: Edge<PathEdgeData>[] = [...edgeMap.entries()].map(([key, edge]) => ({
      id: key,
      source: edge.source,
      target: edge.target,
      type: "path",
      data: {
        label: edge.label,
        citationId: edge.citationId,
        citationNumber: edge.citationId ? answer.citations.findIndex((citation) => citation.id === edge.citationId) + 1 : 0,
        onOpen: onOpenEvidence,
      },
    }));
    return { nodes: flowNodes, edges: flowEdges, height: rankCount * RANK_GAP + 40 };
  }, [answer, onOpenEvidence]);

  return (
    <div className="overflow-hidden rounded-xl bg-paper ring-1 ring-inset ring-line" style={{ height }}>
      <ReactFlow
        nodes={nodes}
        edges={edges}
        nodeTypes={nodeTypes}
        edgeTypes={edgeTypes}
        fitView
        fitViewOptions={{ padding: 0.08, maxZoom: 1 }}
        nodesDraggable={false}
        nodesConnectable={false}
        elementsSelectable={false}
        panOnDrag
        zoomOnScroll={false}
        zoomOnPinch
        preventScrolling={false}
        minZoom={0.5}
        maxZoom={1.2}
      />
    </div>
  );
}
