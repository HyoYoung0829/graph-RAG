"""6. 임베딩: KURE v3 API(OpenAI 호환 /embeddings)로 청크 벡터를 만든다.

입력은 embed_text()(보고서 제목 + 절 경로 + 원문). 결과는 (sha256, 청커 버전, 임베딩 형식, 모델) 단위로 캐시한다.
KURE v3는 질의와 문서를 다르게 인코딩하도록 학습되어, input_type(query·document)을 넣어야 한다.
넣지 않으면 서버가 학습 접두어를 붙이지 않아 검색 품질이 크게 떨어진다(1단계에서 확인).
"""
from __future__ import annotations

import time

import httpx

from .. import cache
from ..config import env
from .chunk import EMBED_FORMAT, VERSION as CHUNK_VERSION, Chunk, embed_text

BATCH = 8  # API 한도: input 최대 8개
RETRIES = 5
DIM = 2048


class Embedder:
    def __init__(self) -> None:
        self.url = env("KURE_API_URL")
        self.model = env("KURE_MODEL")
        self.client = httpx.Client(headers={"Authorization": "Bearer " + env("KURE_API_KEY")}, timeout=120)

    def __call__(self, texts: list[str], input_type: str) -> list[list[float]]:
        assert input_type in ("query", "document")
        out: list[list[float]] = []
        for i in range(0, len(texts), BATCH):
            out.extend(self._batch(texts[i:i + BATCH], input_type))
        return out

    def _batch(self, texts: list[str], input_type: str) -> list[list[float]]:
        for attempt in range(RETRIES):
            try:
                r = self.client.post(self.url, json={"model": self.model, "input": texts, "input_type": input_type})
                if r.status_code in (429,) or r.status_code >= 500:
                    raise httpx.HTTPStatusError("retryable", request=r.request, response=r)
                r.raise_for_status()
                data = sorted(r.json()["data"], key=lambda d: d["index"])
                vecs = [d["embedding"] for d in data]
                if len(vecs) != len(texts) or any(len(v) != DIM for v in vecs):
                    raise ValueError(f"임베딩 응답 형식 이상: {len(vecs)}개, 차원 {[len(v) for v in vecs[:3]]}")
                return vecs
            except (httpx.TransportError, httpx.HTTPStatusError):
                if attempt == RETRIES - 1:
                    raise
                time.sleep(2 ** attempt)  # 지수 백오프
        raise RuntimeError("unreachable")


def embed(chunks: list[Chunk], sha256: str, title: str) -> tuple[dict[str, list[float]], str]:
    """chunk_id → 벡터, 모델 이름."""
    embedder = Embedder()
    version = f"{CHUNK_VERSION}.{EMBED_FORMAT}.{embedder.model}.document"
    cached = cache.load_json(sha256, "embed", version)
    if cached and set(cached) == {c.chunk_id for c in chunks}:
        return cached, embedder.model
    vecs = embedder([embed_text(c, title) for c in chunks], "document")
    result = {c.chunk_id: v for c, v in zip(chunks, vecs)}
    cache.save_json(sha256, "embed", version, result)
    return result, embedder.model
