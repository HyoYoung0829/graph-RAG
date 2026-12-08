"""HTTP API. 프론트(Next.js)가 쓰는 계약의 원본이다. 스키마는 schemas.py, OpenAPI는 /openapi.json.

실행 (저장소 루트):
    cd backend && uv run --env-file ../.env uvicorn app.api.main:app --port 8000
OpenAPI를 파일로 (프론트 타입 생성용):
    cd backend && uv run python -m app.api.export_openapi
"""
from __future__ import annotations

import os
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from ..ingest.stages.load import driver
from . import decisions, evaluation, graph, pdf, repo
from . import schemas as S
from .ask import AskService

STATE: dict = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    STATE["drv"] = driver()
    STATE["ask"] = AskService(STATE["drv"])
    yield
    STATE["drv"].close()


app = FastAPI(title="철도사고 Graph RAG API", version="0.1.0", lifespan=lifespan,
              description="ARAIB 철도사고 조사보고서와 합성 사내 문서로 만든 지식 그래프·검색·답변 API")
app.add_middleware(CORSMiddleware, allow_origins=os.environ.get("CORS_ORIGINS", "http://localhost:3000").split(","),
                   allow_methods=["GET", "POST"], allow_headers=["*"])


def drv():
    return STATE["drv"]


def paginate(items: list, page: int, page_size: int) -> dict:
    start = (page - 1) * page_size
    return {"items": items[start:start + page_size], "total": len(items), "page": page, "page_size": page_size}


def _has(q: str | None, *fields) -> bool:
    return not q or any(q.lower() in str(f or "").lower() for f in fields)


def _sort(items: list, key: str, order: str) -> list:
    return sorted(items, key=lambda x: (getattr(x, key) is None, getattr(x, key) or ""), reverse=order == "desc")


PageQ = Query(1, ge=1)
SizeQ = Query(20, ge=1, le=200)
Order = Literal["asc", "desc"]


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/api/stats", response_model=S.Stats)
def get_stats():
    return repo.stats(drv())


@app.get("/api/facets", response_model=S.Facets)
def get_facets():
    return repo.facets(drv())


# --- 사고 ---

@app.get("/api/incidents", response_model=S.Page[S.IncidentRow])
def list_incidents(q: str | None = None, accident_type: str | None = None, line: str | None = None,
                   operator: str | None = None, place: str | None = None, year: str | None = None,
                   freight: bool | None = None, has_final: bool | None = None,
                   sort: Literal["accident_date", "first_published", "recommendation_count", "title"] = "accident_date",
                   order: Order = "desc", page: int = PageQ, page_size: int = SizeQ):
    rows = [r for r in repo.incident_rows(drv())
            if _has(q, r.title, r.incident_id, r.line, *r.places)
            and (not accident_type or r.accident_type == accident_type) and (not line or r.line == line)
            and (not operator or r.operator == operator) and (not place or place in r.places)
            and (not year or (r.accident_date or "").startswith(year))
            and (freight is None or bool(r.freight) == freight) and (has_final is None or r.has_final == has_final)]
    rows = sorted(rows, key=lambda r: r.recommendation_count, reverse=order == "desc") if sort == "recommendation_count" \
        else _sort(rows, sort, order)
    return paginate(rows, page, page_size)


@app.get("/api/incidents/{incident_id}", response_model=S.IncidentDetail)
def get_incident(incident_id: str):
    d = repo.incident_detail(drv(), incident_id)
    if not d:
        raise HTTPException(404, "사고가 없습니다")
    return d


# --- 보고서 ---

@app.get("/api/reports", response_model=S.Page[S.ReportRow])
def list_reports(q: str | None = None, report_kind: str | None = None, year: str | None = None,
                 incident_id: str | None = None,
                 sort: Literal["published_date", "report_no", "accident_date"] = "published_date",
                 order: Order = "desc", page: int = PageQ, page_size: int = SizeQ):
    rows = [r for r in repo.report_rows(drv())
            if _has(q, r.title, r.report_id, r.report_no) and (not report_kind or r.report_kind == report_kind)
            and (not year or (r.published_date or "").startswith(year)) and (not incident_id or r.incident_id == incident_id)]
    return paginate(_sort(rows, sort, order), page, page_size)


@app.get("/api/reports/{report_id}", response_model=S.ReportDetail)
def get_report(report_id: str):
    d = repo.report_detail(drv(), report_id)
    if not d:
        raise HTTPException(404, "보고서가 없습니다")
    return d


@app.get("/api/reports/{report_id}/pdf", response_model=S.ReportPdf,
         responses={404: {"description": "보고서나 원문 PDF 경로가 없음"}, 503: {"description": "Storage 연결 실패"}})
def get_report_pdf(report_id: str):
    """원문 PDF를 짧게(10분) 열어 보는 서명 URL. 만료되면 다시 부른다."""
    found, path, pages = repo.report_pdf_source(drv(), report_id)
    if not found:
        raise HTTPException(404, "보고서가 없습니다")
    if not path:
        raise HTTPException(404, "이 보고서는 원문 PDF 경로가 기록되지 않았습니다")
    try:
        url, expires_at = pdf.signed_url(path)
    except pdf.StorageUnavailable as e:
        raise HTTPException(503, str(e)) from None
    return S.ReportPdf(url=url, expires_at=expires_at, page_count=pages)


# --- 권고 ---

@app.get("/api/recommendations", response_model=S.Page[S.RecommendationRow])
def list_recommendations(q: str | None = None, organization: str | None = None, urgent: bool | None = None,
                         year: str | None = None, incident_id: str | None = None, report_id: str | None = None,
                         as_of: S.AsOf | None = Query(None, description="주면 이날까지 공개된 권고만, 이날 기준 이행 상태를 붙여 낸다"),
                         status: S.RecStatus | None = Query(None, description="as_of와 함께 쓴다"),
                         sort: Literal["published_date", "rec_id"] = "published_date",
                         order: Order = "desc", page: int = PageQ, page_size: int = SizeQ):
    rows = [r for r in repo.recommendation_rows(drv())
            if _has(q, r.text, r.rec_id, r.incident_title, *(x.name for x in r.recipients))
            and (not organization or any(x.name == organization for x in r.recipients))
            and (urgent is None or r.urgent == urgent) and (not year or (r.published_date or "").startswith(year))
            and (not incident_id or r.incident_id == incident_id) and (not report_id or r.report_id == report_id)
            and repo.visible_on(r.published_date, as_of)]
    rows = _sort(rows, sort, order)
    if status:   # 상태로 거르려면 전체의 상태가 필요하다
        st = repo.statuses(drv(), [r.rec_id for r in rows], as_of)
        rows = [r.model_copy(update={"status": st.get(r.rec_id)}) for r in rows if st.get(r.rec_id)
                and st[r.rec_id].status == status]
        return paginate(rows, page, page_size)
    out = paginate(rows, page, page_size)
    if as_of:
        st = repo.statuses(drv(), [r.rec_id for r in out["items"]], as_of)
        out["items"] = [r.model_copy(update={"status": st.get(r.rec_id)}) for r in out["items"]]
    return out


@app.get("/api/recommendations/{rec_id}", response_model=S.RecommendationDetail)
def get_recommendation(rec_id: str, as_of: S.AsOf | None = Query(None, description="주면 이날 기준 이행 상태. 이날 공개 전 권고는 404")):
    d = repo.recommendation_detail(drv(), rec_id, as_of)
    if not d:
        if as_of and repo.recommendation_detail(drv(), rec_id, None):
            raise HTTPException(404, f"기준일 {as_of}에는 아직 공개되지 않은 권고입니다")
        raise HTTPException(404, "권고가 없습니다")
    return d


@app.get("/api/organizations", response_model=list[S.OrganizationCount])
def list_organizations():
    return repo.organization_counts(drv())


# --- 그래프 ---

@app.get("/api/graph/neighborhood", response_model=S.Graph)
def graph_neighborhood(node_id: str = Query(..., description="'라벨:키' (예: Incident:I268424)"),
                       depth: int = Query(1, ge=1, le=2), limit: int = Query(300, ge=1, le=2000),
                       labels: list[S.NodeLabel] | None = Query(None, description="이 라벨의 노드만 넓힌다")):
    try:
        return graph.neighborhood(drv(), node_id, depth, limit, labels)
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.get("/api/graph/overview", response_model=S.Graph)
def graph_overview(labels: list[S.NodeLabel] = Query(["Incident", "Report", "Organization"]),
                   limit: int = Query(3000, ge=1, le=10000)):
    return graph.overview(drv(), labels, limit)


# --- 질문하기 ---

@app.post("/api/ask", response_model=S.AskResponse)
def ask(req: S.AskRequest):
    return STATE["ask"].ask(req)


# --- 평가 ---

@app.get("/api/evaluation/decisions", response_model=list[S.Decision])
def list_decisions():
    return decisions.decisions()


@app.get("/api/evaluation/runs", response_model=list[S.EvaluationRun])
def list_runs():
    return evaluation.runs()


@app.get("/api/evaluation/runs/{run_id}", response_model=S.EvaluationRunDetail)
def get_run(run_id: str):
    d = evaluation.run_detail(run_id)
    if not d:
        raise HTTPException(404, "평가 결과가 없습니다")
    return d


@app.get("/api/evaluation/questions", response_model=list[S.EvaluationQuestion])
def list_questions():
    return evaluation.questions()
