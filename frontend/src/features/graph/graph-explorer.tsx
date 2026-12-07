"use client";

import { ArrowUpRight, Network, X } from "lucide-react";
import dynamic from "next/dynamic";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useCallback, useMemo, useState } from "react";

import { api, unwrap, type Graph, type GraphEdge, type GraphNode, type NodeLabel } from "@/api/client";
import { cn } from "@/components/ui/cn";
import { SearchInput } from "@/components/ui/search-input";
import { SegmentedControl } from "@/components/ui/segmented-control";
import { StateMessage } from "@/components/ui/state-message";
import { useResource } from "@/components/use-resource";
import { NODE_COLOR, NODE_LABEL_DESCRIPTION, NODE_LABEL_NAME, NODE_LABEL_ORDER, relationName } from "@/domain/labels";

import { visibleProps } from "./node-props";

const GraphCanvas = dynamic(() => import("./graph-canvas"), {
  ssr: false,
  loading: () => <div className="skeleton h-full w-full" aria-hidden />,
});

const DEFAULT_LABELS: NodeLabel[] = ["Incident", "Report", "Recommendation", "Organization"];

/** 노드의 상세 화면 주소. 화면이 없는 라벨은 null. */
function entityHref(node: GraphNode) {
  const key = node.id.slice(node.id.indexOf(":") + 1);
  switch (node.label) {
    case "Incident": return `/incidents/${encodeURIComponent(key)}`;
    case "Report": return `/reports/${encodeURIComponent(key)}`;
    case "Recommendation": return `/recommendations/${encodeURIComponent(key)}`;
    case "Organization": return `/recommendations?organization=${encodeURIComponent(key)}`;
    default: return null;
  }
}

function Dot({ label }: { label: NodeLabel }) {
  return <span className="inline-block size-2.5 shrink-0 rounded-full" style={{ background: NODE_COLOR[label] }} aria-hidden />;
}

function NodePanel({
  node,
  graph,
  onSelect,
  onExpand,
  onClose,
}: {
  node: GraphNode;
  graph: Graph;
  onSelect: (id: string) => void;
  onExpand: (id: string) => void;
  onClose: () => void;
}) {
  const nodes = useMemo(() => new Map(graph.nodes.map((item) => [item.id, item])), [graph.nodes]);
  const connections = graph.edges
    .filter((edge) => edge.source === node.id || edge.target === node.id)
    .map((edge) => ({ edge, other: nodes.get(edge.source === node.id ? edge.target : edge.source), outgoing: edge.source === node.id }))
    .filter((item): item is { edge: GraphEdge; other: GraphNode; outgoing: boolean } => Boolean(item.other));
  const groups = new Map<string, typeof connections>();
  for (const item of connections) groups.set(item.edge.type, [...(groups.get(item.edge.type) ?? []), item]);
  const href = entityHref(node);
  const props = visibleProps(node.props, node.name);
  // 원인·권고는 제목이 한 줄 요약이라 원문 전체를 제목 아래 따로 보인다.
  const original = typeof node.props.text === "string" && node.props.text !== node.name ? node.props.text : null;

  return (
    <div className="flex h-full flex-col">
      <div className="border-b border-line px-4 py-3">
        <div className="flex items-start justify-between gap-2">
          <p className="flex items-center gap-1.5 text-xs font-semibold text-ink-muted"><Dot label={node.label} />{NODE_LABEL_NAME[node.label]}</p>
          <button type="button" onClick={onClose} className="inline-flex size-7 items-center justify-center rounded-lg text-ink-subtle hover:bg-sunken hover:text-ink" aria-label="선택 해제">
            <X className="size-4" aria-hidden />
          </button>
        </div>
        <h2 className="mt-1 text-lg font-bold leading-snug tracking-[-0.02em]">{node.name}</h2>
        {original && (
          <p className="mt-1.5 whitespace-pre-wrap break-words text-[0.8125rem] leading-5 text-ink-muted">
            <span className="mr-1 text-[0.6875rem] font-semibold text-ink-subtle">원문</span>{original}
          </p>
        )}
        <div className="mt-2 flex flex-wrap gap-3 text-xs font-semibold">
          <button type="button" onClick={() => onExpand(node.id)} className="inline-flex items-center gap-1 text-action hover:underline">
            <Network className="size-3.5" aria-hidden />주변만 보기
          </button>
          {href && <Link href={href} className="inline-flex items-center gap-0.5 text-action hover:underline">상세 화면<ArrowUpRight className="size-3.5" aria-hidden /></Link>}
        </div>
      </div>
      <div className="min-h-0 flex-1 space-y-4 overflow-y-auto px-4 py-3">
        {props.length > 0 && (
          <dl className="space-y-1 text-xs">
            {props.map(([key, value]) => (
              <div key={key} className="grid grid-cols-[6rem_minmax(0,1fr)] gap-2">
                <dt className="truncate text-ink-subtle" title={key}>{key}</dt>
                <dd className="break-words">{value}</dd>
              </div>
            ))}
          </dl>
        )}
        <div>
          <h3 className="text-xs font-semibold text-ink-subtle">지금 그림에 보이는 연결 {connections.length}개</h3>
          {connections.length === 0 && <p className="mt-1 text-xs text-ink-muted">‘주변만 보기’로 이 노드의 연결을 불러옵니다.</p>}
          <div className="mt-2 space-y-3">
            {[...groups.entries()].map(([type, items]) => (
              <section key={type} aria-label={relationName(type)}>
                <p className="text-[0.6875rem] font-semibold text-ink-muted"><span className="font-mono">{type}</span> · {relationName(type)} · {items.length}</p>
                <ul className="mt-1 space-y-0.5">
                  {items.slice(0, 30).map(({ edge, other, outgoing }) => (
                    <li key={edge.id}>
                      <button type="button" onClick={() => onSelect(other.id)} className="flex w-full items-center gap-2 rounded-md px-2 py-1 text-left text-[0.8125rem] hover:bg-sunken">
                        <span className="text-ink-subtle" aria-hidden>{outgoing ? "→" : "←"}</span>
                        <Dot label={other.label} />
                        <span className="min-w-0 flex-1 truncate">{other.name}</span>
                        {typeof edge.props.raw_name === "string" && edge.props.raw_name !== other.name && (
                          <span className="truncate text-[0.6875rem] text-ink-subtle" title="보고서에 적힌 이름">{edge.props.raw_name}</span>
                        )}
                      </button>
                    </li>
                  ))}
                  {items.length > 30 && <li className="px-2 text-xs text-ink-subtle">외 {items.length - 30}개</li>}
                </ul>
              </section>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}

function Summary({ graph }: { graph: Graph }) {
  const counts = new Map<NodeLabel, number>();
  for (const node of graph.nodes) counts.set(node.label, (counts.get(node.label) ?? 0) + 1);
  const relations = new Map<string, number>();
  for (const edge of graph.edges) relations.set(edge.type, (relations.get(edge.type) ?? 0) + 1);
  const maxCount = Math.max(1, ...counts.values());
  return (
    <div className="graph-directory space-y-5 px-5 py-5">
      <div>
        <h3 className="text-xs font-semibold text-ink-subtle">노드 {graph.nodes.length.toLocaleString("ko-KR")}개</h3>
        <ul className="mt-1.5 space-y-1 text-sm">
          {NODE_LABEL_ORDER.filter((label) => counts.has(label)).map((label) => (
            <li key={label} className="grid grid-cols-[1fr_auto] gap-x-2 gap-y-1" title={NODE_LABEL_DESCRIPTION[label]}>
              <span className="flex items-center gap-2"><Dot label={label} />{NODE_LABEL_NAME[label]}</span>
              <span className="tabular text-ink-muted">{counts.get(label)}</span>
              <span className="degree-track" aria-hidden><i style={{ width: `${(100 * (counts.get(label) ?? 0)) / maxCount}%` }} /></span>
            </li>
          ))}
        </ul>
      </div>
      <div className="flex items-start gap-3 rounded-xl bg-paper px-3.5 py-3 text-[0.8125rem] leading-5 text-ink-muted ring-1 ring-inset ring-line">
        <p>그래프의 점을 고르면 이곳에 속성과 연결 목록, 원문 근거가 표시됩니다.</p>
      </div>
      <details>
        <summary className="text-xs font-semibold text-ink-subtle">관계 {graph.edges.length.toLocaleString("ko-KR")}개 보기</summary>
        <ul className="mt-1.5 space-y-1 text-sm">
          {[...relations.entries()].sort((a, b) => b[1] - a[1]).map(([type, count]) => (
            <li key={type} className="flex items-center justify-between gap-2">
              <span><span className="font-mono text-xs">{type}</span> <span className="text-xs text-ink-subtle">{relationName(type)}</span></span>
              <span className="tabular text-ink-muted">{count}</span>
            </li>
          ))}
        </ul>
      </details>
    </div>
  );
}

export function GraphExplorer() {
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const focus = params.get("node");
  // 사고에서 권고·원인까지는 두 단계(사고 ← 보고서 → 권고)라 기본은 2단계다.
  const depth = params.get("depth") === "1" ? 1 : 2;
  const labelsParam = params.get("labels");
  const labels = useMemo(
    () => (labelsParam ? (labelsParam.split(",").filter((label) => label in NODE_LABEL_NAME) as NodeLabel[]) : DEFAULT_LABELS),
    [labelsParam],
  );
  // 주변 보기에서도 처음에는 아무것도 고르지 않는다. 고르면 그 이웃만 남기고 흐려져 주변 전체가 안 보인다.
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [search, setSearch] = useState("");

  const key = focus ? `nb|${focus}|${depth}` : `ov|${labels.join(",")}`;
  const { resource, retry } = useResource(key, (signal) =>
    focus
      ? unwrap(api.GET("/api/graph/neighborhood", { params: { query: { node_id: focus, depth, limit: 400 } }, signal }))
      : unwrap(api.GET("/api/graph/overview", { params: { query: { labels, limit: 3000 } }, signal })),
  );
  const graph = resource.status === "ready" ? resource.data : resource.status === "loading" ? resource.stale ?? null : null;

  const setParams = useCallback(
    (changes: Record<string, string | null>) => {
      const next = new URLSearchParams(params.toString());
      for (const [k, v] of Object.entries(changes)) {
        if (v) next.set(k, v);
        else next.delete(k);
      }
      const text = next.toString();
      router.replace(text ? `${pathname}?${text}` : pathname, { scroll: false });
    },
    [params, pathname, router],
  );

  const expand = (id: string) => {
    setSelectedId(id);
    setParams({ node: id });
  };
  const toggleLabel = (label: NodeLabel) => {
    const next = labels.includes(label) ? labels.filter((item) => item !== label) : [...labels, label];
    if (next.length === 0) return;
    setParams({ labels: next.join(",") });
  };

  const selected = graph && selectedId ? graph.nodes.find((node) => node.id === selectedId) ?? null : null;
  const matches = useMemo(() => {
    const text = search.trim().toLowerCase();
    if (!graph || !text) return [];
    return graph.nodes.filter((node) => node.name.toLowerCase().includes(text) || node.id.toLowerCase().includes(text)).slice(0, 12);
  }, [graph, search]);

  return (
    <div className="graph-workspace">
      <aside aria-label="그래프 조건" className="graph-tools">
        <div>
          <SearchInput label="노드 찾기" value={search} onChange={setSearch} placeholder="이름이나 ID" delay={120} />
          {search && (
            <ul className="mt-2 space-y-0.5" aria-label="찾은 노드">
              {matches.length === 0 && <li className="px-2 py-1.5 text-xs text-ink-subtle">지금 그림에 없는 노드입니다.</li>}
              {matches.map((node) => (
                <li key={node.id}>
                  <button type="button" onClick={() => { setSelectedId(node.id); setSearch(""); }} className="flex w-full items-center gap-2 rounded-md px-2 py-1 text-left text-[0.8125rem] hover:bg-sunken">
                    <Dot label={node.label} />
                    <span className="truncate">{node.name}</span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>

        {focus ? (
          <div className="flex flex-wrap items-center gap-3">
            <span className="text-xs font-semibold text-ink-subtle">주변 보기</span>
            <button type="button" onClick={() => setSelectedId(focus)} className="max-w-[14rem] truncate font-mono text-xs hover:underline" title={focus}>{focus}</button>
            <SegmentedControl legend="단계" size="sm" value={String(depth)} onChange={(value) => setParams({ depth: value === "1" ? "1" : null })} options={[{ value: "1", label: "1단계" }, { value: "2", label: "2단계" }]} />
            <button type="button" onClick={() => setParams({ node: null, depth: null })} className="text-xs font-semibold text-action hover:underline">전체 그래프로</button>
          </div>
        ) : (
          <details className="graph-types">
            <summary>노드 유형 <strong>{labels.length}</strong></summary>
            <fieldset>
              <legend>보여 줄 노드</legend>
              <p className="text-[0.6875rem] leading-4 text-ink-subtle">고른 유형 사이의 관계만 그립니다.</p>
              <ul className="mt-2 space-y-1">
                {NODE_LABEL_ORDER.map((label) => (
                  <li key={label}>
                    <label className="flex cursor-pointer items-center gap-2 text-sm" title={NODE_LABEL_DESCRIPTION[label]}>
                      <input type="checkbox" checked={labels.includes(label)} onChange={() => toggleLabel(label)} className="accent-current" />
                      <Dot label={label} />
                      {NODE_LABEL_NAME[label]}
                    </label>
                  </li>
                ))}
              </ul>
            </fieldset>
          </details>
        )}

        <p className="text-xs tabular text-ink-muted" aria-live="polite">
          {graph ? (
            <>
              노드 <strong className="text-ink">{graph.nodes.length.toLocaleString("ko-KR")}</strong> · 관계 <strong className="text-ink">{graph.edges.length.toLocaleString("ko-KR")}</strong> 표시 중
              {graph.truncated && <span className="ml-1 font-semibold text-unresolved">· 개수 제한으로 일부만</span>}
              {resource.status === "loading" && " · 불러오는 중"}
            </>
          ) : "불러오는 중…"}
        </p>
      </aside>

      <section aria-label="지식 그래프 그림" className={cn("relative overflow-hidden rounded-2xl shadow-[var(--shadow-card)] ring-1 ring-line", resource.status === "loading" && "opacity-80")}>
        {resource.status === "error" ? (
          <div className="p-4"><StateMessage tone="error" title="그래프를 불러오지 못했습니다" onRetry={retry}>{resource.message}</StateMessage></div>
        ) : graph ? (
          <GraphCanvas subgraph={graph} selectedId={selectedId} onSelect={setSelectedId} />
        ) : (
          <div className="skeleton h-full w-full" aria-hidden />
        )}
      </section>

      <aside aria-label="선택한 노드" className="graph-inspector rounded-2xl bg-surface shadow-[var(--shadow-card)] ring-1 ring-line">
        {graph && selected ? (
          <NodePanel node={selected} graph={graph} onSelect={setSelectedId} onExpand={expand} onClose={() => setSelectedId(null)} />
        ) : graph ? (
          <Summary graph={graph} />
        ) : null}
      </aside>
    </div>
  );
}
