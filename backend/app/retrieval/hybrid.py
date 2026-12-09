"""RRF(Reciprocal Rank Fusion): 여러 검색기의 순위를 점수 없이 순위만으로 합친다.

score(청크) = Σ 가중치 / (RRF_K + 순위). 가중치를 생략하면 모두 1이다.
BM25 점수와 코사인 유사도는 척도가 달라 직접 더할 수 없어서 순위만 쓴다.
RRF_K=60은 원 논문(Cormack et al., 2009)의 기본값이다.
"""
from __future__ import annotations

from .keyword import Hit

RRF_K = 60


def rrf(*rankings: list[Hit], k: int = 10, rrf_k: int = RRF_K, weights: tuple[float, ...] | None = None) -> list[Hit]:
    if weights is not None and len(weights) != len(rankings):
        raise ValueError("검색 순위와 가중치 개수가 다릅니다")
    score: dict[str, float] = {}
    for hits, weight in zip(rankings, weights if weights is not None else (1.0,) * len(rankings)):
        for h in hits:
            score[h.chunk_id] = score.get(h.chunk_id, 0.0) + weight / (rrf_k + h.rank)
    top = sorted(score.items(), key=lambda kv: (-kv[1], kv[0]))[:k]
    return [Hit(cid, s, i + 1) for i, (cid, s) in enumerate(top)]
