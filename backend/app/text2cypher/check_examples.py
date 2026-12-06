"""few-shot 예시 검증: 예시마다 조건 칸을 정리·조립·실행해 값이 그래프에 있고 결과가 나오는지 본다.

실행 (저장소 루트):
    cd backend && uv run --env-file ../.env python -m app.text2cypher.check_examples
"""
from __future__ import annotations

import json
import sys

from ..ingest.stages.load import driver
from .gold import ids_in
from .run import execute
from .slots import EXAMPLES, build_cypher, catalog, clean


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    exs = [json.loads(l) for l in EXAMPLES.read_text(encoding="utf-8").splitlines() if l.strip()]
    drv = driver()
    bad = 0
    try:
        cat = catalog(drv)
        for e in exs:
            c, notes = clean(e["slots"], cat)
            ex = execute(drv, *build_cypher(c, e.get("as_of")))
            n = len(ids_in(ex["rows"], c["target"]))
            flag = "X" if notes or ex["status"] != "ok" else ("?" if n == 0 else "O")
            bad += flag == "X"
            print(f"{flag} {e['id']:6} {c['target']:9} 결과 {n:3} | {e['question'][:50]}"
                  + (f" | {notes}" if notes else "") + (f" | {ex['error'][:100]}" if ex["error"] else ""))
    finally:
        drv.close()
    print(f"예시 {len(exs)} · 문제 {bad} (X: 값이 그래프에 없거나 실행 실패, ?: 결과 0건)")


if __name__ == "__main__":
    main()
