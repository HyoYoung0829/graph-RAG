"use client";

import { ControlsContainer, FullScreenControl, SigmaContainer, ZoomControl, useCamera, useLoadGraph, useRegisterEvents, useSetSettings, useSigma } from "@react-sigma/core";
import "@react-sigma/core/lib/style.css";
import { Plus, Minus, Scan, Maximize2, Minimize2 } from "lucide-react";
import Graph from "graphology";
import { random } from "graphology-layout";
import forceAtlas2 from "graphology-layout-forceatlas2";
import { useEffect, useMemo, useState } from "react";

import type { Graph as ApiGraph, NodeLabel } from "@/api/client";
import { NODE_COLOR } from "@/domain/labels";

import { canvasLabel } from "./node-props";

type NodeAttributes = { x: number; y: number; size: number; color: string; label: string; nodeType: NodeLabel };
type EdgeAttributes = { color: string; size: number };

const BASE_SIZE: Partial<Record<NodeLabel, number>> = { Organization: 6, Incident: 4.5, Report: 3.2, Recommendation: 3, Cause: 2.8, CauseType: 5, Line: 5, VehicleClass: 4.5 };
const DIM_NODE = "#e4e4e8";
const EDGE = "#dcdce2";
const EDGE_ACTIVE = "#6b6b76";

function buildGraph(subgraph: ApiGraph) {
  const graph = new Graph<NodeAttributes, EdgeAttributes>({ type: "undirected", multi: false });
  const degree = new Map<string, number>();
  for (const edge of subgraph.edges) {
    degree.set(edge.source, (degree.get(edge.source) ?? 0) + 1);
    degree.set(edge.target, (degree.get(edge.target) ?? 0) + 1);
  }
  for (const node of subgraph.nodes) {
    const hub = node.label === "Organization" || node.label === "CauseType" || node.label === "Line";
    const extra = hub ? Math.sqrt(degree.get(node.id) ?? 0) * 1.4 : Math.sqrt(degree.get(node.id) ?? 0) * 0.4;
    graph.addNode(node.id, { x: 0, y: 0, size: (BASE_SIZE[node.label] ?? 3) + extra, color: NODE_COLOR[node.label], label: canvasLabel(node.name), nodeType: node.label });
  }
  for (const edge of subgraph.edges) {
    if (!graph.hasEdge(edge.source, edge.target)) graph.addEdge(edge.source, edge.target, { color: EDGE, size: 0.8 });
  }
  // 같은 그래프는 항상 같은 배치가 나오도록 고정 시드로 흩어 놓은 뒤 힘 기반 배치를 돌린다.
  let seed = 7;
  random.assign(graph, { scale: 100, rng: () => ((seed = (seed * 16807) % 2147483647) / 2147483647) });
  if (graph.order > 1) {
    forceAtlas2.assign(graph, {
      iterations: graph.order > 600 ? 300 : 600,
      settings: {
        ...forceAtlas2.inferSettings(graph),
        outboundAttractionDistribution: true,
        gravity: 1,
        scalingRatio: 8,
        slowDown: 2,
        barnesHutOptimize: graph.order > 300,
      },
    });
  }
  return graph;
}

function GraphController({
  subgraph,
  selectedId,
  onSelect,
}: {
  subgraph: ApiGraph;
  selectedId: string | null;
  onSelect: (id: string | null) => void;
}) {
  const sigma = useSigma<NodeAttributes, EdgeAttributes>();
  const loadGraph = useLoadGraph<NodeAttributes, EdgeAttributes>();
  const registerEvents = useRegisterEvents<NodeAttributes, EdgeAttributes>();
  const setSettings = useSetSettings<NodeAttributes, EdgeAttributes>();
  const { reset } = useCamera();
  const [hoveredId, setHoveredId] = useState<string | null>(null);
  const graph = useMemo(() => buildGraph(subgraph), [subgraph]);

  useEffect(() => {
    loadGraph(graph);
    reset({ duration: 0 });
  }, [graph, loadGraph, reset]);

  useEffect(() => {
    registerEvents({
      clickNode: (event) => onSelect(event.node),
      clickStage: () => onSelect(null),
      enterNode: (event) => setHoveredId(event.node),
      leaveNode: () => setHoveredId(null),
    });
  }, [registerEvents, onSelect]);

  // 선택(또는 마우스를 올린) 노드와 이웃만 진하게, 나머지는 흐리게 그린다.
  useEffect(() => {
    const activeId = hoveredId ?? selectedId;
    const active = activeId && sigma.getGraph().hasNode(activeId) ? activeId : null;
    const neighbors = active ? new Set(sigma.getGraph().neighbors(active)) : null;
    setSettings({
      nodeReducer: (node, data) => {
        if (!active || !neighbors) return data;
        if (node === active) return { ...data, highlighted: true, zIndex: 2, forceLabel: true };
        if (neighbors.has(node)) return { ...data, zIndex: 1, forceLabel: neighbors.size <= 24 };
        return { ...data, color: DIM_NODE, label: null, zIndex: 0 };
      },
      edgeReducer: (edge, data) => {
        if (!active) return data;
        const [source, target] = sigma.getGraph().extremities(edge);
        if (source === active || target === active) return { ...data, color: EDGE_ACTIVE, size: 1.4 };
        return { ...data, hidden: true };
      },
    });
  }, [hoveredId, selectedId, setSettings, sigma, graph]);

  // 그래프를 그린 다음 프레임에 이동한다. 그리기 전에는 노드 화면 좌표가 없어 카메라가 어긋난다.
  useEffect(() => {
    if (!selectedId || !graph.hasNode(selectedId)) return;
    const frame = requestAnimationFrame(() => {
      const display = sigma.getNodeDisplayData(selectedId);
      if (!display || !Number.isFinite(display.x) || !Number.isFinite(display.y)) return;
      const camera = sigma.getCamera();
      // 노드가 많을 때만 확대하고, 주변만 보는 작은 그래프는 가운데로만 옮긴다.
      const ratio = graph.order > 60 ? Math.min(camera.ratio, 0.6) : camera.ratio;
      camera.animate({ x: display.x, y: display.y, ratio }, { duration: 400 });
    });
    return () => cancelAnimationFrame(frame);
  }, [selectedId, graph, sigma]);

  return null;
}

/** 지식 그래프 그림. 마우스로 확대·이동·선택하고, 같은 일은 옆 패널의 목록으로도 할 수 있다. */
export default function GraphCanvas(props: { subgraph: ApiGraph; selectedId: string | null; onSelect: (id: string | null) => void }) {
  return (
    <SigmaContainer
      style={{ height: "100%", width: "100%", background: "transparent" }}
      settings={{
        allowInvalidContainer: true,
        renderEdgeLabels: false,
        defaultEdgeColor: EDGE,
        labelFont: "Pretendard Variable, Pretendard, sans-serif",
        labelSize: 12,
        labelWeight: "600",
        labelColor: { color: "#3f3f46" },
        labelDensity: 0.6,
        labelGridCellSize: 80,
        labelRenderedSizeThreshold: 7,
        zIndex: true,
        minCameraRatio: 0.03,
        maxCameraRatio: 4,
      }}
    >
      <GraphController {...props} />
      <ControlsContainer position="bottom-right">
        <ZoomControl labels={{ zoomIn: "확대", zoomOut: "축소", reset: "전체 보기" }}><Plus /><Minus /><Scan /></ZoomControl>
        <FullScreenControl labels={{ enter: "전체 화면", exit: "전체 화면 끝내기" }}><Maximize2 /><Minimize2 /></FullScreenControl>
      </ControlsContainer>
    </SigmaContainer>
  );
}
