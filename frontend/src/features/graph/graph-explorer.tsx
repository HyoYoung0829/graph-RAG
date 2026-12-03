"use client";

import { ArrowUpRight, Crosshair, MousePointerClick, X } from "lucide-react";
import dynamic from "next/dynamic";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useCallback, useMemo, useState } from "react";

import { SegmentedControl } from "@/components/ui/segmented-control";
import { SearchInput } from "@/components/ui/search-input";
import { StateMessage } from "@/components/ui/state-message";
import { cn } from "@/components/ui/cn";
import { useResource } from "@/components/use-resource";
import { dataSource } from "@/data-access";
import { buildAdjacency, countByType, selectSubgraph } from "@/domain/graph-view";
import { normalizeSearch } from "@/domain/list-query";
import { NODE_COLOR, NODE_TYPE_DESCRIPTION, NODE_TYPE_LABEL, RELATION_LABEL, reportIdOfParagraph } from "@/domain/labels";
import type { KnowledgeEdge, KnowledgeGraph, KnowledgeNode, KnowledgeNodeType } from "@/domain/types";

const GraphCanvas = dynamic(() => import("./graph-canvas"), {
  ssr: false,
  loading: () => <div className="flex h-full items-center justify-center text-sm text-ink-muted">그래프를 준비하는 중입니다…</div>,
});

const TYPE_ORDER: KnowledgeNodeType[] = ["incident", "recommendation", "agency", "report", "finding"];
const DEFAULT_TYPES: KnowledgeNodeType[] = ["incident", "recommendation", "agency"];

function TypeDot({ type, className }: { type: KnowledgeNodeType; className?: string }) {
  return <span className={cn("inline-block size-2.5 shrink-0 rounded-full", className)} style={{ background: NODE_COLOR[type] }} aria-hidden />;
}

function detailHref(node: KnowledgeNode, edges: { edge: KnowledgeEdge; neighbor: string }[], nodes: Map<string, KnowledgeNode>) {
  const incidentNeighbor = edges.map(({ neighbor }) => nodes.get(neighbor)).find((item) => item?.type === "incident");
  switch (node.type) {
    case "incident": return { href: `/incidents/${node.id}`, label: "사건 상세" };
    case "report": return { href: `/reports/${node.id}`, label: "보고서 열기" };
    case "agency": return { href: `/recommendations?agencyId=${node.id}`, label: "이 기관의 안전권고" };
    case "recommendation": return incidentNeighbor ? { href: `/incidents/${incidentNeighbor.id}#recommendations`, label: "사건의 안전권고 보기" } : null;
    case "finding": return incidentNeighbor ? { href: `/incidents/${incidentNeighbor.id}#findings`, label: "사건의 조사 결과 보기" } : null;
  }
}

function NodeDetail({
  node,
  graph,
  adjacency,
  nodes,
  onSelect,
  onFocus,
  onClose,
}: {
  node: KnowledgeNode;
  graph: KnowledgeGraph;
  adjacency: ReturnType<typeof buildAdjacency>;
  nodes: Map<string, KnowledgeNode>;
  onSelect: (id: string) => void;
  onFocus: () => void;
  onClose: () => void;
}) {
  const connections = adjacency.get(node.id) ?? [];
  const groups = TYPE_ORDER.map((type) => ({
    type,
    items: connections.filter(({ neighbor }) => nodes.get(neighbor)?.type === type),
  })).filter((group) => group.items.length > 0);
  const link = detailHref(node, connections, nodes);

  return (
    <div className="flex h-full flex-col">
      <div className="border-b border-line px-5 py-4">
        <div className="flex items-start gap-2">
          <p className="flex flex-1 items-center gap-1.5 text-xs font-semibold text-ink-muted">
            <TypeDot type={node.type} />
            {NODE_TYPE_LABEL[node.type]}
          </p>
          <button type="button" onClick={onClose} className="inline-flex size-7 items-center justify-center rounded-lg text-ink-subtle hover:bg-sunken hover:text-ink" aria-label="선택 해제">
            <X className="size-4" aria-hidden />
          </button>
        </div>
        <h2 className="mt-1 text-lg font-bold leading-snug tracking-[-0.02em]">{node.label}</h2>
        <p className="mt-1 text-[0.8125rem] leading-5 text-ink-muted">{node.detail}</p>
        <div className="mt-3 flex flex-wrap gap-2">
          <button type="button" onClick={onFocus} className="inline-flex h-8 items-center gap-1.5 rounded-lg bg-primary px-3 text-[0.8125rem] font-semibold text-white hover:bg-primary-hover">
            <Crosshair className="size-4" aria-hidden />
            주변만 보기
          </button>
          {link && (
            <Link href={link.href} className="inline-flex h-8 items-center gap-1 rounded-lg px-3 text-[0.8125rem] font-semibold ring-1 ring-line hover:bg-sunken">
              {link.label}
              <ArrowUpRight className="size-4" aria-hidden />
            </Link>
          )}
        </div>
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto px-5 py-4">
        <h3 className="text-xs font-semibold text-ink-subtle">연결 {connections.length}개</h3>
        <div className="mt-3 space-y-4">
          {groups.map((group) => (
            <section key={group.type} aria-label={`${NODE_TYPE_LABEL[group.type]} 연결`}>
              <h4 className="flex items-center gap-1.5 text-[0.8125rem] font-semibold">
                <TypeDot type={group.type} />
                {NODE_TYPE_LABEL[group.type]}
                <span className="tabular font-normal text-ink-subtle">{group.items.length}</span>
              </h4>
              <ul className="mt-1.5 space-y-1">
                {group.items.slice(0, 30).map(({ edge, neighbor }) => {
                  const target = nodes.get(neighbor) as KnowledgeNode;
                  return (
                    <li key={edge.id} className="rounded-lg ring-1 ring-line">
                      <button type="button" onClick={() => onSelect(neighbor)} className="block w-full rounded-lg px-3 py-2 text-left hover:bg-paper">
                        <span className="block text-[0.8125rem] font-medium leading-snug">{target.label}</span>
                        <span className="mt-0.5 block text-xs text-ink-subtle">{RELATION_LABEL[edge.relation]}</span>
                      </button>
                      {edge.paragraphId && (
                        <Link href={`/reports/${reportIdOfParagraph(edge.paragraphId)}?p=${edge.paragraphId}`} className="block border-t border-line px-3 py-1.5 text-xs font-semibold text-action hover:bg-paper">
                          관계의 근거 문단 보기
                        </Link>
                      )}
                    </li>
                  );
                })}
                {group.items.length > 30 && <li className="px-1 text-xs text-ink-subtle">외 {group.items.length - 30}개 · ‘주변만 보기’로 좁혀 보세요.</li>}
              </ul>
            </section>
          ))}
        </div>
        {graph.nodes.length === 0 && null}
      </div>
    </div>
  );
}

function Overview({ graph, adjacency, nodes, onSelect }: { graph: KnowledgeGraph; adjacency: ReturnType<typeof buildAdjacency>; nodes: Map<string, KnowledgeNode>; onSelect: (id: string) => void }) {
  const agencies = graph.nodes
    .filter((node) => node.type === "agency")
    .map((node) => ({ node, degree: adjacency.get(node.id)?.length ?? 0 }))
    .sort((a, b) => b.degree - a.degree)
    .slice(0, 6);
  return (
    <div className="space-y-5 px-5 py-5">
      <div className="flex items-start gap-3 rounded-xl bg-paper px-3.5 py-3 text-[0.8125rem] leading-5 text-ink-muted ring-1 ring-inset ring-line">
        <MousePointerClick className="mt-0.5 size-4 shrink-0" aria-hidden />
        <p>점을 누르면 연결된 사건·권고·기관과 그 관계의 근거 문단을 볼 수 있습니다. 이름으로 찾으면 선택한 항목의 주변 연결부터 볼 수 있습니다.</p>
      </div>
      <section>
        <h3 className="text-xs font-semibold text-ink-subtle">그래프의 구성</h3>
        <ul className="mt-2 space-y-2">
          {TYPE_ORDER.map((type) => (
            <li key={type} className="flex items-start gap-2 text-[0.8125rem]">
              <TypeDot type={type} className="mt-1.5" />
              <span><span className="font-semibold">{NODE_TYPE_LABEL[type]}</span> <span className="text-ink-muted">· {NODE_TYPE_DESCRIPTION[type]}</span></span>
            </li>
          ))}
        </ul>
      </section>
      <section>
        <h3 className="text-xs font-semibold text-ink-subtle">연결이 많은 기관</h3>
        <ul className="mt-2 space-y-1">
          {agencies.map(({ node, degree }) => (
            <li key={node.id}>
              <button type="button" onClick={() => onSelect(node.id)} className="flex w-full items-center justify-between gap-3 rounded-lg px-2.5 py-1.5 text-left text-[0.8125rem] hover:bg-sunken">
                <span className="flex items-center gap-2 font-medium"><TypeDot type="agency" />{nodes.get(node.id)?.label}</span>
                <span className="tabular text-ink-subtle">연결 {degree}</span>
              </button>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}

export function GraphExplorer() {
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const { resource, retry } = useResource("knowledge-graph", (options) => dataSource.getKnowledgeGraph(options));
  const [search, setSearch] = useState("");

  const selectedId = params.get("node");
  const depth = params.get("depth") === "2" ? 2 : params.get("depth") === "1" ? 1 : 0;
  const types = useMemo(() => {
    const value = params.get("types");
    if (!value) return DEFAULT_TYPES;
    return value.split(",").filter((type): type is KnowledgeNodeType => TYPE_ORDER.includes(type as KnowledgeNodeType));
  }, [params]);

  const update = useCallback((changes: Record<string, string | null>) => {
    const next = new URLSearchParams(params.toString());
    for (const [key, value] of Object.entries(changes)) {
      if (value) next.set(key, value);
      else next.delete(key);
    }
    const text = next.toString();
    router.replace(text ? `${pathname}?${text}` : pathname, { scroll: false });
  }, [params, pathname, router]);

  const graph = resource.status === "ready" ? resource.data : null;
  const derived = useMemo(() => {
    if (!graph) return null;
    const adjacency = buildAdjacency(graph);
    const nodes = new Map(graph.nodes.map((node) => [node.id, node]));
    return { adjacency, nodes, totals: countByType(graph.nodes) };
  }, [graph]);

  const selected = selectedId && derived?.nodes.get(selectedId) ? derived.nodes.get(selectedId)! : null;
  // 선택한 노드의 유형이 꺼져 있으면 함께 보여준다. 선택만 바뀌고 범위가 전체면 그래프를 다시 배치하지 않는다.
  const selectedType = selected?.type ?? null;
  const focusId = depth > 0 && selected ? selected.id : null;
  const visibleTypes = useMemo(() => (selectedType && !types.includes(selectedType) ? [...types, selectedType] : types), [selectedType, types]);
  const subgraph = useMemo(() => {
    if (!graph || !derived) return null;
    return selectSubgraph(graph, derived.adjacency, { types: visibleTypes, focusId, depth });
  }, [graph, derived, visibleTypes, depth, focusId]);

  const select = useCallback((id: string | null) => update({ node: id, ...(id ? {} : { depth: null }) }), [update]);

  const matches = useMemo(() => {
    if (!graph || !search) return [];
    const needle = normalizeSearch(search);
    return graph.nodes.filter((node) => normalizeSearch(`${node.label} ${node.detail}`).includes(needle)).slice(0, 8);
  }, [graph, search]);

  if (resource.status === "error") return <StateMessage tone="error" title="지식 그래프를 불러오지 못했습니다" onRetry={retry}>{resource.message}</StateMessage>;

  return (
    <div className="grid gap-4 lg:h-[calc(100dvh-14rem)] lg:min-h-[36rem] lg:grid-cols-[16.5rem_minmax(0,1fr)] xl:grid-cols-[13.5rem_minmax(0,1fr)_18rem]">
      <aside aria-label="그래프 필터" className="order-2 space-y-5 lg:order-none overflow-y-auto rounded-2xl bg-surface p-4 shadow-[var(--shadow-card)] ring-1 ring-line">
        <div>
          <SearchInput label="노드 찾기" value={search} onChange={setSearch} placeholder="사건, 기관, 권고 번호…" delay={120} />
          {search && (
            <ul className="mt-2 space-y-0.5" aria-label="찾은 노드">
              {matches.length === 0 && <li className="px-2 py-1.5 text-xs text-ink-subtle">찾은 노드가 없습니다.</li>}
              {matches.map((node) => (
                <li key={node.id}>
                  <button type="button" onClick={() => { update({ node: node.id, depth: "1" }); setSearch(""); }} className="flex w-full items-start gap-2 rounded-lg px-2 py-1.5 text-left hover:bg-sunken">
                    <TypeDot type={node.type} className="mt-1.5" />
                    <span className="min-w-0">
                      <span className="block truncate text-[0.8125rem] font-medium">{node.label}</span>
                      <span className="block truncate text-xs text-ink-subtle">{NODE_TYPE_LABEL[node.type]}</span>
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>

        <fieldset>
          <legend className="text-xs font-semibold text-ink-subtle">노드 유형</legend>
          <div className="mt-2 space-y-1">
            {TYPE_ORDER.map((type) => {
              const checked = types.includes(type);
              return (
                <label key={type} className="flex cursor-pointer items-center gap-2.5 rounded-lg px-2 py-1.5 text-[0.8125rem] hover:bg-sunken has-[:focus-visible]:outline has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-focus">
                  <input
                    type="checkbox"
                    checked={checked}
                    onChange={() => {
                      const next = checked ? types.filter((item) => item !== type) : [...types, type];
                      update({ types: next.length ? TYPE_ORDER.filter((item) => next.includes(item)).join(",") : "none" });
                    }}
                    className="size-4 accent-[var(--color-primary)]"
                  />
                  <TypeDot type={type} />
                  <span className="flex-1 font-medium">{NODE_TYPE_LABEL[type]}</span>
                  <span className="tabular text-xs text-ink-subtle">{derived?.totals[type] ?? "–"}</span>
                </label>
              );
            })}
          </div>
        </fieldset>

        <SegmentedControl
          legend="보기 범위"
          size="sm"
          value={selected ? String(depth) : "0"}
          onChange={(value) => update({ depth: value === "0" ? null : value })}
          options={[
            { value: "0", label: "전체" },
            ...(selected ? [{ value: "1", label: "주변 1단계" }, { value: "2", label: "주변 2단계" }] : []),
          ]}
        />
        {!selected && <p className="-mt-3 text-xs text-ink-subtle">노드를 선택하면 주변만 볼 수 있습니다.</p>}

        <p className="border-t border-line pt-3 text-xs tabular text-ink-muted" aria-live="polite">
          {subgraph ? <>노드 <strong className="text-ink">{subgraph.nodes.length.toLocaleString("ko-KR")}</strong> · 관계 <strong className="text-ink">{subgraph.edges.length.toLocaleString("ko-KR")}</strong> 표시 중</> : "불러오는 중…"}
        </p>
        <p className="text-xs leading-5 text-ink-subtle">그래프에는 처리가 끝난 보고서에서 추출한 내용만 들어갑니다. 반영 대기·실패 보고서는 보고서 목록에서 확인하세요.</p>
      </aside>

      <section aria-label="지식 그래프 그림" className="relative order-1 h-[26rem] lg:order-none overflow-hidden rounded-2xl bg-surface shadow-[var(--shadow-card)] ring-1 ring-line lg:h-auto">
        <p className="sr-only">그래프 그림은 마우스로 탐색합니다. 키보드로는 노드 찾기와 오른쪽 연결 목록을 이용하세요.</p>
        {subgraph && subgraph.nodes.length > 0 && <GraphCanvas subgraph={subgraph} selectedId={selected?.id ?? null} onSelect={select} />}
        {subgraph && subgraph.nodes.length === 0 && (
          <div className="flex h-full items-center justify-center p-6 text-center text-sm text-ink-muted">선택한 유형의 노드가 없습니다. 왼쪽에서 노드 유형을 하나 이상 고르세요.</div>
        )}
        {!subgraph && <div className="flex h-full items-center justify-center text-sm text-ink-muted" role="status">지식 그래프를 불러오는 중입니다…</div>}
        <ul className="pointer-events-none absolute left-3 top-3 flex flex-wrap gap-x-3 gap-y-1 rounded-lg bg-surface/90 px-2.5 py-1.5 text-xs ring-1 ring-line" aria-label="범례">
          {visibleTypes.map((type) => (
            <li key={type} className="flex items-center gap-1.5"><TypeDot type={type} />{NODE_TYPE_LABEL[type]}</li>
          ))}
        </ul>
      </section>

      <aside aria-label="선택한 노드" className="order-3 overflow-hidden lg:order-none rounded-2xl bg-surface shadow-[var(--shadow-card)] ring-1 ring-line lg:col-span-2 xl:col-span-1">
        {graph && derived && selected && (
          <NodeDetail
            node={selected}
            graph={graph}
            adjacency={derived.adjacency}
            nodes={derived.nodes}
            onSelect={select}
            onFocus={() => update({ depth: depth === 0 ? "1" : String(depth) })}
            onClose={() => select(null)}
          />
        )}
        {graph && derived && !selected && <Overview graph={graph} adjacency={derived.adjacency} nodes={derived.nodes} onSelect={select} />}
      </aside>
    </div>
  );
}
