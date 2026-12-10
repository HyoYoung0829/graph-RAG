"""답 쓰는 모델 호출. 같은 프롬프트를 Codex CLI(구독) 또는 OpenAI API로 보낸다.

- codex: 실험용. 비용이 없고 5시간 사용 한도가 있다. 빈 임시 폴더에서 읽기 전용으로 실행하고, 도구를 쓰지 말라는
  앞말을 붙인다. Codex 자체 지시문이 함께 들어가므로 토큰 수는 정확히 남지 않는다.
- openai: 서비스·최종 비교용. OPENAI_API_KEY가 필요하다. 토큰 수를 남긴다.
바꿔 끼우면 비교 대상(모든 검색 방식)을 같은 모델로 다시 돌린다.

질문 경로(라우터·T2C 조건 채우기·답 쓰기·검사)는 generator()로 받는다. 어느 쪽을 쓸지는 환경 변수 LLM_GENERATOR
(codex|openai, 기본 codex) 하나로 정한다(2026-12-08, 외부 검토 지적 6). 일회성 추출(graph/, followup/)은 Codex 그대로다.
"""
from __future__ import annotations

import os
import subprocess
import tempfile
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

import httpx

MODEL = "gpt-6-luna"
EFFORT = "medium"
CODEX = Path(os.environ.get("USERPROFILE", str(Path.home()))) / ".codex/plugins/.plugin-appserver/codex.exe"
CODEX_PREFIX = ("도구, 명령 실행, 파일 읽기를 하지 말고, 아래 [시스템 프롬프트]와 [사용자 메시지]에 따라 "
                "요구한 출력만 바로 쓴다.\n\n")


@dataclass
class Reply:
    text: str
    seconds: float
    usage: dict = field(default_factory=dict)  # openai만: input/output/reasoning 토큰


class CodexGenerator:
    name = "codex"

    def __init__(self, model: str = MODEL, effort: str = EFFORT, timeout: int = 900) -> None:
        self.model, self.effort, self.timeout = model, effort, timeout

    def __call__(self, system: str, user: str) -> Reply:
        prompt = f"{CODEX_PREFIX}[시스템 프롬프트]\n{system}\n\n[사용자 메시지]\n{user}"
        with tempfile.TemporaryDirectory(prefix="answer_") as work:
            out = Path(work) / "out.txt"
            t0 = time.perf_counter()
            p = subprocess.run(
                [str(CODEX), "exec", "-m", self.model, "--skip-git-repo-check", "-s", "read-only",
                 "-c", f'model_reasoning_effort="{self.effort}"', "-o", str(out), "-"],
                input=prompt, cwd=work, capture_output=True, text=True, encoding="utf-8", errors="replace",
                timeout=self.timeout)
            seconds = time.perf_counter() - t0
            if p.returncode != 0 or not out.exists():
                raise RuntimeError(f"codex 실패 (code {p.returncode}): {p.stderr[-500:]}")
            return Reply(out.read_text(encoding="utf-8"), seconds)


class Usage:
    """OpenAI 호출의 누적 토큰·시간. 최종 비교에서 질문 하나 앞뒤로 snapshot()을 빼 질문별 비용을 낸다(캐시된 호출은 0)."""

    KEYS = ("calls", "input", "cached", "output", "reasoning", "seconds")
    # all_*: 캐시에서 꺼낸 호출까지 더한 값(캐시가 없었다면 든 비용). 같은 근거로 두 방식이 같은 답 프롬프트를 만들면
    # 뒤 방식은 캐시를 써서 실제 비용이 0이 되므로, 방식별 비용 비교는 all_*로 한다.
    ALL = tuple(f"all_{k}" for k in KEYS)

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.total = dict.fromkeys(self.KEYS + self.ALL, 0)

    def _put(self, prefix: str, u: dict, seconds: float) -> None:
        self.total[f"{prefix}calls"] += 1
        for k in ("input", "cached", "output", "reasoning"):
            self.total[f"{prefix}{k}"] += u.get(k) or 0
        self.total[f"{prefix}seconds"] += seconds or 0

    def add(self, u: dict, seconds: float) -> None:
        with self.lock:
            self._put("", u, seconds)
            self._put("all_", u, seconds)

    def hit(self, rec: dict) -> None:
        """캐시에서 꺼낸 OpenAI 응답(usage에 input이 있는 기록)을 all_*에만 더한다."""
        u = rec.get("usage") or {}
        if u.get("input") is not None:
            with self.lock:
                self._put("all_", u, rec.get("seconds") or 0)

    def snapshot(self) -> dict:
        with self.lock:
            return dict(self.total)

    @staticmethod
    def diff(after: dict, before: dict) -> dict:
        return {k: round(after[k] - before[k], 1) if k == "seconds" else after[k] - before[k] for k in after}


USAGE = Usage()


class OpenAIGenerator:
    """OpenAI Responses API(2026-12-08 첫 실행으로 응답 형식 확인). 429·5xx·연결 오류는 잠깐 쉬고 다시 부른다."""
    name = "openai"

    def __init__(self, model: str | None = None, effort: str | None = None, tries: int = 5) -> None:
        self.model = model or os.environ.get("LLM_MODEL") or MODEL
        self.effort = effort or os.environ.get("LLM_EFFORT") or EFFORT
        self.key, self.tries = os.environ["OPENAI_API_KEY"], tries

    def __call__(self, system: str, user: str) -> Reply:
        t0 = time.perf_counter()
        for n in range(self.tries):
            try:
                r = httpx.post("https://api.openai.com/v1/responses", timeout=600,
                               headers={"Authorization": f"Bearer {self.key}"},
                               json={"model": self.model, "instructions": system, "input": user,
                                     "reasoning": {"effort": self.effort}})
                if r.status_code == 429 or r.status_code >= 500:
                    raise httpx.HTTPStatusError(f"{r.status_code}: {r.text[:200]}", request=r.request, response=r)
                r.raise_for_status()
                break
            except (httpx.TransportError, httpx.HTTPStatusError) as e:
                status = getattr(getattr(e, "response", None), "status_code", None)
                if n == self.tries - 1 or (status is not None and status != 429 and status < 500):
                    raise
                time.sleep(5 * 2 ** n)
        body = r.json()
        text = "".join(c.get("text", "") for o in body.get("output", []) if o.get("type") == "message"
                       for c in o.get("content", []))
        u = body.get("usage", {})
        usage = {"input": u.get("input_tokens"), "cached": (u.get("input_tokens_details") or {}).get("cached_tokens"),
                 "output": u.get("output_tokens"),
                 "reasoning": (u.get("output_tokens_details") or {}).get("reasoning_tokens")}
        seconds = time.perf_counter() - t0
        USAGE.add(usage, seconds)
        return Reply(text, seconds, usage)


class QueueGenerator:
    """Claude 서브에이전트가 답하는 호출(2026-12-09부터 API를 쓰지 않는다). 프롬프트를 대기열 폴더에 파일로 두고
    서브에이전트가 쓴 답 파일을 기다린다. 서브에이전트는 app.answer.queue_worker로 요청을 하나씩 가져가 답을 넣는다.

    폴더(LLM_QUEUE, 기본 evaluation/llm_queue): req/<id>.json(대기) → work/<id>.json(가져감) → res/<id>.txt(답).
    """
    name = "claude-subagent"

    def __init__(self, timeout: int = 7200, root: Path | None = None) -> None:
        from ..ingest.config import ROOT
        self.root = Path(root or os.environ.get("LLM_QUEUE") or ROOT / "evaluation/llm_queue")
        self.model = os.environ.get("LLM_MODEL") or "claude-subagent"
        self.effort = "-"
        self.timeout = timeout
        for d in ("req", "work", "res"):
            (self.root / d).mkdir(parents=True, exist_ok=True)

    def __call__(self, system: str, user: str) -> Reply:
        import hashlib
        import json
        # 같은 요청은 같은 번호: 실행이 멈췄다 다시 돌 때 이미 받은 답을 쓰고, 기다리는 요청을 겹쳐 내지 않는다
        rid = "q" + hashlib.sha256(f"{system}\x00{user}".encode()).hexdigest()[:20]
        out = self.root / "res" / f"{rid}.txt"
        if not out.exists() and not (self.root / "req" / f"{rid}.json").exists()                 and not (self.root / "work" / f"{rid}.json").exists():
            tmp = self.root / "req" / f"{rid}.tmp"
            tmp.write_text(json.dumps({"id": rid, "system": system, "user": user}, ensure_ascii=False), encoding="utf-8")
            tmp.rename(self.root / "req" / f"{rid}.json")
        t0 = time.perf_counter()
        while not out.exists():
            if time.perf_counter() - t0 > self.timeout:
                raise RuntimeError(f"서브에이전트 답 없음: {rid}")
            time.sleep(1)
        return Reply(out.read_text(encoding="utf-8"), time.perf_counter() - t0)


def generator(name: str | None = None):
    """name이 없으면 LLM_GENERATOR(기본 codex)를 쓴다."""
    name = name or os.environ.get("LLM_GENERATOR") or "codex"   # .env에 빈 값이면 codex
    return {"codex": CodexGenerator, "openai": OpenAIGenerator, "queue": QueueGenerator}[name]()
