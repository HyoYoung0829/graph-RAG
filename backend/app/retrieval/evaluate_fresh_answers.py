"""Fresh-question comparison through AskService, with a temporary weighted RRF candidate."""
from __future__ import annotations

import json
import sys

from ..api.ask import AskService
from ..api.schemas import AskRequest
from ..ingest.config import ROOT
from ..ingest.stages.chunk import embed_text
from ..ingest.stages.load import driver
from .diagnose_rrf import weighted_rrf
from .keyword import KeywordIndex, place_names

DATA = ROOT / "evaluation/datasets/retrieval_fresh_20261209.jsonl"
OUT = ROOT / "evaluation/results/retrieval_fresh_answers_2026-12-09.jsonl"


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    rows = [json.loads(x) for x in DATA.read_text(encoding="utf-8").splitlines() if x.strip()]
    d = driver()
    try:
        service = AskService(d)
        service._ready()
        ret, runner = service.runner.ret, service.runner
        chunks = ret._chunks
        internal = list(runner.internal.values())
        ids = [c.chunk_id for c in chunks] + [x["id"] for x in internal]
        texts = [embed_text(c, ret.titles[ret.owner[c.chunk_id]]) for c in chunks] + [
            f"{x['title']} ({x['doc_no'] or ''}, {x['date'] or ''})\n{x['text']}" for x in internal]
        kw = KeywordIndex(ids, texts, place_names(list(ret.titles.values())))
        vector_search = runner.vec.search
        use_weighted = False

        def search(query, k=10, exclude=frozenset()):
            if not use_weighted:
                return vector_search(query, k, exclude)
            bm = kw.search(query, 50, exclude)
            vec = vector_search(query, 50, exclude)
            return weighted_rrf(bm, vec, 0.5)[:k]

        runner.hybrid_search = search
        results = []
        for row in rows:
            for method in ("vector", "weighted"):
                use_weighted = method == "weighted"
                req = AskRequest(question=row["question"], as_of="2026-12-09", method="vector")
                response = service.ask(req)
                result = {"id": row["id"], "split": row["split"], "method": method, "question": row["question"],
                          "answer": response.answer, "text": response.text, "claims": [x.model_dump() for x in response.claims],
                          "citations": response.citations, "evidence": [x.model_dump(exclude={"text"}) for x in response.evidence], "seconds": response.seconds}
                results.append(result)
                OUT.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in results) + "\n", encoding="utf-8")
                print(row["id"], method, response.seconds, flush=True)
    finally:
        d.close()


if __name__ == "__main__":
    main()
