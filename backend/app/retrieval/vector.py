"""벡터 검색: 질의를 KURE(input_type=query)로 임베딩하고 Neo4j 벡터 인덱스에서 청크를 찾는다."""
from __future__ import annotations

from neo4j import Driver

from ..ingest.stages.embed import Embedder
from ..ingest.stages.load import VECTOR_INDEX
from .keyword import Hit


class VectorSearch:
    def __init__(self, drv: Driver, embedder: Embedder | None = None) -> None:
        self.drv = drv
        self.embedder = embedder or Embedder()

    def search(self, query: str, k: int = 10, exclude: frozenset[str] = frozenset()) -> list[Hit]:
        """exclude: 빼야 하는 청크 ID. 인덱스에서 k+len(exclude)개를 받아 빼므로 남은 것만으로 상위 k개가 찬다."""
        qv = self.embedder([query], "query")[0]
        with self.drv.session() as s:
            # Neo4j 2026.x: db.index.vector.queryNodes는 폐기 예정이고 Cypher 25의 SEARCH 절로 바뀌었다
            rows = s.run(f"""
                CYPHER 25
                MATCH (c:Chunk)
                SEARCH c IN (VECTOR INDEX {VECTOR_INDEX} FOR $qv LIMIT $k) SCORE AS score
                RETURN c.chunk_id AS chunk_id, score
                ORDER BY score DESC
            """, k=k + len(exclude), qv=qv).data()
        kept = [r for r in rows if r["chunk_id"] not in exclude][:k]
        return [Hit(r["chunk_id"], r["score"], i + 1) for i, r in enumerate(kept)]
