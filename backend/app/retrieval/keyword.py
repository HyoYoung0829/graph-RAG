"""키워드 검색: Kiwi 형태소 토큰 + bm25s(Lucene 방식 점수). 인덱스는 메모리에 두고 청크 목록에서 다시 만든다.

토큰화 규칙(tokenizer-v1)
- 남기는 품사: 일반·고유 명사, 수사, 숫자, 외국어, 한자, 어근, 동사·형용사 어간, 일련번호(2026-5, 4.2.1)·해시태그(#1509)
- 버리는 품사: 조사, 어미, 의존 명사(번·호·량), 기호
- space_tolerance=1: 형태소 안 공백 1개를 허용한다. 원문 줄바꿈 자리의 공백(`사 고`)을 일부 복원한다.
  `화 차`처럼 복원되지 않는 경우가 남는다.
- 사용자 사전: 보고서 제목의 역·노선·건널목 이름(예: 도담역, 중앙선)을 고유명사로 넣는다. 넣지 않으면 Kiwi가
  같은 `도담역`을 문맥에 따라 `도담역` 또는 `도담`+`역`으로 나눠 질의와 문서가 어긋난다.

색인 입력은 임베딩과 같은 embed_text()(보고서 제목 + 절 경로 + 원문)다. 절 제목에만 있는 말
(예: `4.2 (주) 성신양회에 대하여` 아래 권고 문장)도 찾을 수 있게 한다.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

import bm25s
from kiwipiepy import Kiwi

TOKENIZER_VERSION = "tokenizer-v1"
PLACE = re.compile(r"[가-힣A-Za-z0-9]+(?:역|선|건널목|터널|철교|교량)$")
KEEP = {"NNG", "NNP", "NR", "SN", "SL", "SH", "XR", "VV", "VA", "W_SERIAL", "W_HASHTAG"}


def place_names(titles: list[str]) -> list[str]:
    """제목에서 역·노선 이름을 뽑는다. `도안-증평역`, `오이도역~`처럼 붙은 구간 표기는 나눈다."""
    words = set()
    for title in titles:
        for w in re.split(r"[\s\-–~∼·,()]+", title):
            if PLACE.match(w) and len(w) >= 2:
                words.add(w)
    return sorted(words)


class Tokenizer:
    def __init__(self, user_words: list[str] = ()) -> None:
        self.kiwi = Kiwi()
        self.kiwi.global_config.space_tolerance = 1
        for w in user_words:
            self.kiwi.add_user_word(w, "NNP")

    def __call__(self, text: str) -> list[str]:
        return [t.form.lower() for t in self.kiwi.tokenize(text) if t.tag in KEEP]


@dataclass
class Hit:
    chunk_id: str
    score: float
    rank: int


class KeywordIndex:
    def __init__(self, chunk_ids: list[str], texts: list[str], user_words: list[str] = ()) -> None:
        self.chunk_ids = chunk_ids
        self.tokenize = Tokenizer(user_words)
        self.retriever = bm25s.BM25(method="lucene")
        self.retriever.index([self.tokenize(t) for t in texts], show_progress=False)

    def search(self, query: str, k: int = 10, exclude: frozenset[str] = frozenset()) -> list[Hit]:
        """exclude: 빼야 하는 청크 ID(예: 질문 기준일 뒤에 공개된 보고서). 빼고 남은 것으로 상위 k개를 채운다."""
        q = self.tokenize(query)
        if not q:
            return []
        n = min(k + len(exclude), len(self.chunk_ids))
        docs, scores = self.retriever.retrieve([q], k=n, show_progress=False)
        kept = [(self.chunk_ids[d], float(s)) for d, s in zip(docs[0], scores[0])
                if s > 0 and self.chunk_ids[d] not in exclude][:k]
        return [Hit(cid, s, i + 1) for i, (cid, s) in enumerate(kept)]
