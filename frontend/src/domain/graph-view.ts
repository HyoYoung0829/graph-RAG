import type { KnowledgeEdge, KnowledgeGraph, KnowledgeNode, KnowledgeNodeType } from "./types.ts";

export type GraphViewOptions = {
  /** 보여줄 노드 유형 */
  types: KnowledgeNodeType[];
  /** 이 노드 주변만 보여준다. null이면 전체 */
  focusId: string | null;
  /** 주변 범위(관계 수) */
  depth: number;
};

export function buildAdjacency(graph: KnowledgeGraph) {
  const adjacency = new Map<string, { edge: KnowledgeEdge; neighbor: string }[]>();
  for (const node of graph.nodes) adjacency.set(node.id, []);
  for (const edge of graph.edges) {
    adjacency.get(edge.source)?.push({ edge, neighbor: edge.target });
    adjacency.get(edge.target)?.push({ edge, neighbor: edge.source });
  }
  return adjacency;
}

/** focusId에서 depth 관계 안에 있는 노드. 유형 필터와 관계없이 모든 노드를 따라간다. */
export function neighborhood(adjacency: ReturnType<typeof buildAdjacency>, focusId: string, depth: number) {
  const visited = new Set([focusId]);
  let frontier = [focusId];
  for (let step = 0; step < depth; step += 1) {
    const next: string[] = [];
    for (const id of frontier) {
      for (const { neighbor } of adjacency.get(id) ?? []) {
        if (visited.has(neighbor)) continue;
        visited.add(neighbor);
        next.push(neighbor);
      }
    }
    frontier = next;
  }
  return visited;
}

/**
 * 화면에 그릴 부분 그래프. 선택한 유형만 남기되 초점 노드는 항상 남긴다.
 * 관계는 양 끝이 모두 남은 것만 그린다.
 */
export function selectSubgraph(graph: KnowledgeGraph, adjacency: ReturnType<typeof buildAdjacency>, options: GraphViewOptions): KnowledgeGraph {
  const types = new Set(options.types);
  const inScope = options.focusId && adjacency.has(options.focusId) ? neighborhood(adjacency, options.focusId, options.depth) : null;
  const nodes: KnowledgeNode[] = graph.nodes.filter(
    (node) => (node.id === options.focusId || types.has(node.type)) && (!inScope || inScope.has(node.id)),
  );
  const kept = new Set(nodes.map((node) => node.id));
  const edges = graph.edges.filter((edge) => kept.has(edge.source) && kept.has(edge.target));
  return { nodes, edges };
}

export function countByType(nodes: KnowledgeNode[]) {
  const counts: Record<KnowledgeNodeType, number> = { incident: 0, report: 0, finding: 0, recommendation: 0, agency: 0 };
  for (const node of nodes) counts[node.type] += 1;
  return counts;
}
