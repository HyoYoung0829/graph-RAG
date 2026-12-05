"""벡터 검색: 질의를 KURE(input_type=query)로 임베딩하고 Neo4j 벡터 인덱스에서 청크를 찾는다.

sources: 찾을 원문의 출처. 실제 보고서 청크는 source가 없거나 'real', 합성 문서 청크는 'synthetic-v0', 'synthetic-v1'.
기본은 실제 보고서만이다(합성 문서를 넣기 전의 결과와 같게). 공정성 조건에 따라 실제만·실제+v0·실제+v0+v1을
나눠 잴 때 바꾼다. 인덱스에서 받은 뒤 거르므로, 걸러질 청크 수만큼 더 받는다.
"""
from __future__ import annotations

from neo4j import Driver

from ..ingest.stages.embed import Embedder
from ..ingest.stages.load import VECTOR_INDEX
from .keyword import Hit


class VectorSearch:
    def __init__(self, drv: Driver, embedder: Embedder | None = None, sources: tuple[str, ...] = ("real",)) -> None:
        self.drv = drv
        self.embedder = embedder or Embedder()
        self.sources = list(sources)
        with drv.session() as s:
            self.other = s.run("MATCH (c:Chunk) WHERE NOT coalesce(c.source, 'real') IN $src RETURN count(c) AS n",
                               src=self.sources).single()["n"]

    def search(self, query: str, k: int = 10, exclude: frozenset[str] = frozenset()) -> list[Hit]:
        """exclude: 빼야 하는 청크 ID. 인덱스에서 k+len(exclude)개를 받아 빼므로 남은 것만으로 상위 k개가 찬다."""
        qv = self.embedder([query], "query")[0]
        with self.drv.session() as s:
            # Neo4j 2026.x: db.index.vector.queryNodes는 폐기 예정이고 Cypher 25의 SEARCH 절로 바뀌었다
            rows = s.run(f"""
                CYPHER 25
                MATCH (c:Chunk)
                SEARCH c IN (VECTOR INDEX {VECTOR_INDEX} FOR $qv LIMIT $k) SCORE AS score
                RETURN c.chunk_id AS chunk_id, score, coalesce(c.source, 'real') AS source
                ORDER BY score DESC
            """, k=k + len(exclude) + self.other, qv=qv).data()
        rows = [r for r in rows if r["source"] in self.sources]
        kept = [r for r in rows if r["chunk_id"] not in exclude][:k]
        return [Hit(r["chunk_id"], r["score"], i + 1) for i, r in enumerate(kept)]
