"""서브에이전트가 QueueGenerator 대기열을 처리하는 도구(2026-12-09).

    uv run python -m app.answer.queue_worker claim     # 요청 하나를 가져가 프롬프트 파일 경로를 출력(최대 10분 기다림)
    uv run python -m app.answer.queue_worker done ID   # work/ID.answer.txt에 쓴 답을 res/ID.txt로 넘긴다

claim 출력: "ID <id>\nPROMPT <경로>\nANSWER <경로>" 또는 대기열이 끝났으면 "STOP"(stop 파일), 10분 동안 없으면 "EMPTY".
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

from ..ingest.config import ROOT

Q = Path(os.environ.get("LLM_QUEUE") or ROOT / "evaluation/llm_queue")
PREFIX = ("너는 프로그램 안에서 언어 모델 한 번의 호출을 대신한다. 도구로 다른 파일을 찾아보지 말고, 아래 [시스템 프롬프트]와 "
          "[사용자 메시지]만 보고 요구한 출력 형식(대개 JSON 하나) 그대로만 쓴다. 설명·코드 블록을 덧붙이지 않는다.\n\n")


def claim(wait: int = 600) -> None:
    t0 = time.time()
    while time.time() - t0 < wait:
        for f in sorted((Q / "req").glob("*.json")):
            dst = Q / "work" / f.name
            try:
                f.rename(dst)
            except OSError:
                continue
            r = json.loads(dst.read_text(encoding="utf-8"))
            prompt = Q / "work" / f"{r['id']}.prompt.txt"
            prompt.write_text(f"{PREFIX}[시스템 프롬프트]\n{r['system']}\n\n[사용자 메시지]\n{r['user']}", encoding="utf-8")
            print(f"ID {r['id']}\nPROMPT {prompt}\nANSWER {Q / 'work' / (r['id'] + '.answer.txt')}")
            return
        if (Q / "stop").exists():
            print("STOP")
            return
        time.sleep(2)
    print("EMPTY")


def done(rid: str) -> None:
    ans = Q / "work" / f"{rid}.answer.txt"
    text = ans.read_text(encoding="utf-8")
    tmp = Q / "res" / f"{rid}.tmp"
    tmp.write_text(text, encoding="utf-8")
    tmp.rename(Q / "res" / f"{rid}.txt")
    print("OK")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    {"claim": lambda: claim(), "done": lambda: done(sys.argv[2])}[sys.argv[1]]()
