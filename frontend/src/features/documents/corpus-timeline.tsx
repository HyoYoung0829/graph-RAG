import type { CorpusSnapshot, Incident, SourceDocument } from "@/domain/types";

const WIDTH = 880;
const HEIGHT = 184;
const PAD_LEFT = 92;
const PAD_RIGHT = 24;
const INCIDENT_Y = 68;
const REPORT_Y = 132;
/** 공개일이 가까운 보고서끼리 겹치지 않도록 위아래로 비켜 놓는 간격 */
const LANE_OFFSET = 18;
const CLOSE_DAYS = 60;

function toTime(date: string) {
  return new Date(`${date}T00:00:00Z`).getTime();
}

/**
 * 사건 발생일과 보고서 공개일을 한 시간축에 놓아, 수집 시점마다 어떤 자료가 있었는지 보여준다.
 * 같은 정보는 아래 표에도 있으므로 그림은 화면 낭독기에서 숨긴다.
 */
export function CorpusTimeline({
  incidents,
  documents,
  snapshots,
  selectedSnapshotId,
}: {
  incidents: Incident[];
  documents: SourceDocument[];
  snapshots: CorpusSnapshot[];
  selectedSnapshotId: string | null;
}) {
  const dates = [...incidents.map((item) => item.occurredAt), ...documents.map((item) => item.publishedAt), ...snapshots.map((item) => item.asOf)];
  const startYear = Math.min(...dates.map((date) => Number(date.slice(0, 4))));
  const endYear = Math.max(...dates.map((date) => Number(date.slice(0, 4)))) + 1;
  const start = toTime(`${startYear}-01-01`);
  const end = toTime(`${endYear}-01-01`);
  const x = (date: string) => PAD_LEFT + ((toTime(date) - start) / (end - start)) * (WIDTH - PAD_LEFT - PAD_RIGHT);

  // 공개일 순으로 놓되, 직전 보고서와 가까우면 다른 줄에 둔다.
  const reportY = new Map<string, number>();
  let previous = null as { date: string; lane: number } | null;
  for (const document of [...documents].sort((a, b) => a.publishedAt.localeCompare(b.publishedAt))) {
    const close: boolean = previous !== null && (toTime(document.publishedAt) - toTime(previous.date)) / 86_400_000 < CLOSE_DAYS;
    const lane: number = close && previous ? (previous.lane === 0 ? 1 : 0) : 0;
    reportY.set(document.id, REPORT_Y + (lane === 1 ? -LANE_OFFSET : 0));
    previous = { date: document.publishedAt, lane };
  }
  const years = Array.from({ length: endYear - startYear }, (_, index) => startYear + index);
  const selected = snapshots.find((item) => item.id === selectedSnapshotId) ?? null;
  const included = (document: SourceDocument) => !selected || selected.documentIds.includes(document.id);

  return (
    <figure className="overflow-x-auto rounded-2xl bg-surface shadow-[var(--shadow-card)] ring-1 ring-line">
      <svg viewBox={`0 0 ${WIDTH} ${HEIGHT}`} className="block min-w-[40rem]" role="img" aria-hidden>
        {years.map((year) => (
          <g key={year}>
            <line x1={x(`${year}-01-01`)} x2={x(`${year}-01-01`)} y1={36} y2={HEIGHT - 22} stroke="var(--color-line)" strokeWidth={1} />
            <text x={x(`${year}-01-01`) + 4} y={HEIGHT - 8} fontSize={11} fill="var(--color-ink-subtle)">{year}</text>
          </g>
        ))}

        <text x={12} y={INCIDENT_Y + 4} fontSize={12} fontWeight={600} fill="var(--color-ink-muted)">사건 발생</text>
        <text x={12} y={REPORT_Y - 5} fontSize={12} fontWeight={600} fill="var(--color-ink-muted)">보고서 공개</text>

        {snapshots.map((snapshot, index) => {
          const active = snapshot.id === selectedSnapshotId;
          return (
            <g key={snapshot.id}>
              <line
                x1={x(snapshot.asOf)} x2={x(snapshot.asOf)} y1={4 + (index % 2) * 14} y2={HEIGHT - 22}
                stroke={active ? "var(--color-action)" : "var(--color-line-strong)"}
                strokeWidth={active ? 2 : 1.5}
                strokeDasharray="4 3"
              />
              <text
                x={x(snapshot.asOf) - 5} y={13 + (index % 2) * 14} fontSize={11} textAnchor="end"
                fontWeight={active ? 700 : 500}
                fill={active ? "var(--color-action)" : "var(--color-ink-subtle)"}
              >
                {index + 1}. {snapshot.label} 기준
              </text>
            </g>
          );
        })}

        {documents.map((document) =>
          document.incidentIds.map((incidentId) => {
            const incident = incidents.find((item) => item.id === incidentId);
            if (!incident) return null;
            return (
              <line
                key={`${document.id}-${incidentId}`}
                x1={x(incident.occurredAt)} y1={INCIDENT_Y + 9}
                x2={x(document.publishedAt)} y2={(reportY.get(document.id) ?? REPORT_Y) - 8}
                stroke="var(--color-line-strong)" strokeWidth={1}
                opacity={included(document) ? 1 : 0.35}
              />
            );
          }),
        )}

        {incidents.map((incident) => (
          <g key={incident.id}>
            <title>{`사건 ${incident.marker} ${incident.title} — ${incident.occurredAt} 발생`}</title>
            <circle cx={x(incident.occurredAt)} cy={INCIDENT_Y} r={9} fill="var(--color-surface)" stroke="var(--color-ink)" strokeWidth={1.5} />
            <text x={x(incident.occurredAt)} y={INCIDENT_Y + 3.5} fontSize={10} fontWeight={700} textAnchor="middle" fill="var(--color-ink)">{incident.marker}</text>
          </g>
        ))}

        {documents.map((document) => {
          const active = included(document);
          return (
            <g key={document.id} opacity={active ? 1 : 0.35}>
              <title>{`${document.title} (${document.reportNumber}) — ${document.publishedAt} 공개${active ? "" : " · 선택한 시점에는 없음"}`}</title>
              <rect
                x={x(document.publishedAt) - 7} y={(reportY.get(document.id) ?? REPORT_Y) - 7} width={14} height={14} rx={3}
                fill={document.kind === "interim_report" ? "var(--color-surface)" : "var(--color-action)"}
                stroke="var(--color-action)" strokeWidth={1.5}
                strokeDasharray={document.kind === "interim_report" ? "3 2" : undefined}
              />
            </g>
          );
        })}
      </svg>
      <figcaption className="flex flex-wrap gap-x-5 gap-y-1 border-t border-line px-4 py-2.5 text-xs text-ink-muted">
        <span className="inline-flex items-center gap-1.5">
          <svg viewBox="0 0 14 14" className="size-3.5" aria-hidden><circle cx="7" cy="7" r="5.5" fill="#fff" stroke="var(--color-ink)" strokeWidth="1.5" /></svg>
          사건 발생일
        </span>
        <span className="inline-flex items-center gap-1.5">
          <svg viewBox="0 0 14 14" className="size-3.5" aria-hidden><rect x="1.5" y="1.5" width="11" height="11" rx="2" fill="var(--color-action)" /></svg>
          최종 보고서 공개일
        </span>
        <span className="inline-flex items-center gap-1.5">
          <svg viewBox="0 0 14 14" className="size-3.5" aria-hidden><rect x="1.5" y="1.5" width="11" height="11" rx="2" fill="#fff" stroke="var(--color-action)" strokeWidth="1.5" strokeDasharray="3 2" /></svg>
          중간 조사 결과 공개일
        </span>
        <span>점선 세로선: 수집 기준일 · 흐린 표시: 선택한 시점에 없는 문서</span>
      </figcaption>
    </figure>
  );
}
