"""답 쓰는 모델 호출. 같은 프롬프트를 Codex CLI(구독) 또는 OpenAI API로 보낸다.

- codex: 실험용. 비용이 없고 5시간 사용 한도가 있다. 빈 임시 폴더에서 읽기 전용으로 실행하고, 도구를 쓰지 말라는
  앞말을 붙인다. Codex 자체 지시문이 함께 들어가므로 토큰 수는 정확히 남지 않는다.
- openai: 서비스·최종 비교용. OPENAI_API_KEY가 필요하다. 토큰 수를 남긴다.
바꿔 끼우면 비교 대상(모든 검색 방식)을 같은 모델로 다시 돌린다.
"""
from __future__ import annotations

import os
import subprocess
import tempfile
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


class OpenAIGenerator:
    """OpenAI Responses API. 아직 키가 없어 실행해 보지 않았다. 처음 쓸 때 응답 형식을 확인한다."""
    name = "openai"

    def __init__(self, model: str = MODEL, effort: str = EFFORT) -> None:
        self.model, self.effort = model, effort
        self.key = os.environ["OPENAI_API_KEY"]

    def __call__(self, system: str, user: str) -> Reply:
        t0 = time.perf_counter()
        r = httpx.post("https://api.openai.com/v1/responses", timeout=300,
                       headers={"Authorization": f"Bearer {self.key}"},
                       json={"model": self.model, "instructions": system, "input": user,
                             "reasoning": {"effort": self.effort}})
        r.raise_for_status()
        body = r.json()
        text = "".join(c.get("text", "") for o in body.get("output", []) if o.get("type") == "message"
                       for c in o.get("content", []))
        u = body.get("usage", {})
        return Reply(text, time.perf_counter() - t0,
                     {"input": u.get("input_tokens"), "output": u.get("output_tokens"),
                      "reasoning": (u.get("output_tokens_details") or {}).get("reasoning_tokens")})


def generator(name: str):
    return {"codex": CodexGenerator, "openai": OpenAIGenerator}[name]()
