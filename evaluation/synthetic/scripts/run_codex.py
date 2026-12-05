"""채운 프롬프트를 Codex(GPT Astra)로 실행하고 응답을 저장한다.

사용: [SYNTHETIC_SET=v1] python evaluation/synthetic/scripts/run_codex.py 01_plan [--effort low] [--limit N] [문서 ID ...]
      (문서 ID를 빼면 그 단계에서 응답이 없는 문서를 모두 실행. --limit로 개수 제한)

- 빈 임시 폴더에서 읽기 전용(-s read-only)으로 실행한다. 생성 역할이 저장소(평가 질문 등)를 보지 않게 하려는 것이다.
- 응답: evaluation/synthetic/v0/responses/{단계}/{문서 ID}.txt (마지막 메시지 원문)
- 실행 기록: evaluation/synthetic/v0/runs/{단계}/{문서 ID}.log (모델, 시각, Codex 출력 전체. 도구 사용 여부 확인용)
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
V0 = ROOT / "evaluation/synthetic" / os.environ.get("SYNTHETIC_SET", "v0")  # v1: SYNTHETIC_SET=v1
CODEX = Path(os.environ["USERPROFILE"]) / ".codex/plugins/.plugin-appserver/codex.exe"
MODEL = "gpt-6.2-astra"
STOP_AT = 95.0  # 5시간 한도 사용률이 이 값 이상이면 다음 문서를 실행하지 않는다
PREFIX = ("도구, 명령 실행, 파일 읽기를 하지 말고, 아래 [시스템 프롬프트]와 [사용자 메시지]에 따라 "
          "요구한 출력만 바로 쓴다.\n\n")


SESSIONS = Path(os.environ["USERPROFILE"]) / ".codex/sessions"


def usage_after(t0):
    """이번 실행의 Codex 세션 기록에서 마지막 사용률(5시간·주간 %)을 읽는다."""
    files = [f for f in SESSIONS.rglob("rollout-*.jsonl") if f.stat().st_mtime >= t0]
    if not files:
        return None
    last = None
    for line in max(files, key=lambda f: f.stat().st_mtime).read_text(encoding="utf-8").splitlines():
        if '"rate_limits"' in line:
            m = re.search(r'"primary":\{"used_percent":([\d.]+).*?"secondary":\{"used_percent":([\d.]+)', line)
            if m:
                last = (float(m.group(1)), float(m.group(2)))
    return last


def run(stage, doc_id, effort=None):
    prompt = (V0 / f"filled/{stage}/{doc_id}.txt").read_text(encoding="utf-8")
    out = V0 / f"responses/{stage}/{doc_id}.txt"
    log = V0 / f"runs/{stage}/{doc_id}.log"
    out.parent.mkdir(parents=True, exist_ok=True)
    log.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="synthetic_") as work:
        t0 = time.time()
        cmd = [str(CODEX), "exec", "-m", MODEL, "--skip-git-repo-check", "-s", "read-only", "-o", str(out)]
        if effort:
            cmd += ["-c", f'model_reasoning_effort="{effort}"']
        p = subprocess.run(cmd + ["-"], input=PREFIX + prompt, cwd=work, capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=2400)  # 05 정답은 입력이 16만 자라 오래 걸린다
    use = usage_after(t0)
    log.write_text(f"model={MODEL}\neffort={effort or 'default'}\nusage_5h_week={use}\nstarted={time.strftime('%Y-%m-%dT%H:%M:%S', time.localtime(t0))}\n"
                   f"seconds={time.time() - t0:.0f}\nreturncode={p.returncode}\n\n--- stdout ---\n{p.stdout}\n"
                   f"--- stderr ---\n{p.stderr}", encoding="utf-8")
    ok = p.returncode == 0 and out.exists() and out.stat().st_size > 0
    print(f"{doc_id}: {'OK' if ok else 'FAIL'} {time.time() - t0:.0f}s 사용률(5시간%, 주간%)={use}", flush=True)
    return ok, use


def main():
    args = sys.argv[1:]
    stage = args.pop(0)
    effort = limit = None
    if "--effort" in args:
        i = args.index("--effort"); effort = args[i + 1]; del args[i:i + 2]
    if "--limit" in args:
        i = args.index("--limit"); limit = int(args[i + 1]); del args[i:i + 2]
    ids = args
    if not ids:
        ids = sorted(f.stem for f in (V0 / f"filled/{stage}").glob("*.txt")
                     if not (V0 / f"responses/{stage}/{f.stem}.txt").exists())
    sys.stdout.reconfigure(encoding="utf-8")
    for i in ids[:limit]:
        ok, use = run(stage, i, effort)
        if not ok:
            print("실패해서 멈춘다. 실행 기록을 확인한 뒤 같은 명령으로 이어서 돌린다.", flush=True)
            sys.exit(1)
        if use and use[0] >= STOP_AT:
            print(f"5시간 한도 사용률 {use[0]}% ≥ {STOP_AT}%: 멈춘다. 한도가 풀린 뒤 같은 명령으로 이어서 돌린다.", flush=True)
            sys.exit(2)


if __name__ == "__main__":
    main()
