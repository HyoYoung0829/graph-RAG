"""이어진 집계 질문의 조건 이어받기: 고치기 전(앞 질문 글만) vs 후(slots-v4: 앞 질문의 조건 + 기준 이어받기 규칙).

개발용 2턴 대화(evaluation/datasets/carry_check_written.jsonl, 별도 작성자가 씀)의 두 번째 질문에서
기간 기준·기간과 사고 집합이 정답과 같은지 본다. 정답 집합은 정답 칸으로 build_cypher를 돌려 얻는다.

실행 (저장소 루트):
    cd backend && uv run --env-file ../.env python -m app.text2cypher.carrycheck
출력: evaluation/results/carry_check_2026-12-06.jsonl
"""
import json
import sys

from ..answer.generate import generator
from ..ingest.config import ROOT
from ..ingest.stages.load import driver
from .gold import ids_in
from .run import build_user, execute
from .schema import GLOSSARY, value_lists
from .slots import SYSTEM, build_cypher, carry_view, catalog, check_and_retry, inherit_basis

DATA = ROOT / "evaluation/datasets/carry_check_written.jsonl"
sys.stdout.reconfigure(encoding="utf-8")
convs = [json.loads(l) for l in DATA.read_text(encoding="utf-8").splitlines() if l.strip()]

drv = driver()
system = SYSTEM + "\n\n" + GLOSSARY + "\n\n" + value_lists(drv)
cat = catalog(drv)
gen = generator("codex")
line_ids = {x for x in cat["lines"]}


def gold_cond(t):
    f = t["filters"]
    c = {"target": "incidents", "date_basis": t["date_basis"], "date_from": t["date_from"], "date_to": t["date_to"]}
    if f.get("freight") in ("True", True):
        c["freight"] = True
    if f.get("accident_type"):
        c["accident_type"] = f["accident_type"]
    if f.get("line"):
        c["lines"] = [x for x in line_ids if f["line"] in x] or [f["line"]]
    return c


def incidents(cond, as_of):
    ex = execute(drv, *build_cypher({**cond, "target": "incidents"}, as_of))
    return ids_in(ex["rows"], "incidents") if ex["status"] == "ok" else None


out = []
for cv in convs:
    t1, t2 = cv["turns"]
    base = {"as_of": cv["as_of"], "context": cv["context"]}
    r1 = check_and_retry(gen, system, build_user({**base, "question": t1["question"]}), cat)
    c1 = r1["cond"] or {}
    item2 = {**base, "question": t2["question"], "previous": [t1["question"]]}
    before = check_and_retry(gen, system, build_user(item2), cat)["cond"] or {}
    after = check_and_retry(gen, system, build_user({**item2, "previous_conditions": carry_view(c1)}), cat)["cond"] or {}
    after, note = inherit_basis(carry_view(c1), after, t2["question"])
    gold = incidents(gold_cond(t2), cv["as_of"])
    row = {"id": cv["id"], "kind": cv["kind"], "gold_n": len(gold or ()),
           "t1": [c1.get("date_basis"), c1.get("date_from"), c1.get("date_to")],
           "t1_ok": [c1.get("date_basis"), c1.get("date_from"), c1.get("date_to")] == [t1["date_basis"], t1["date_from"], t1["date_to"]]}
    for name, c in (("before", before), ("after", after)):
        got = incidents(c, cv["as_of"]) if c else None
        row[name] = {"slots": [c.get("date_basis"), c.get("date_from"), c.get("date_to")],
                     "basis_ok": c.get("date_basis") == t2["date_basis"],
                     "period_ok": (c.get("date_from"), c.get("date_to")) == (t2["date_from"], t2["date_to"]),
                     "set_ok": got == gold, "n": len(got or ())}
    row["guard"] = bool(note)
    out.append(row)
    print(json.dumps(row, ensure_ascii=False), flush=True)
drv.close()

for name in ("before", "after"):
    print(name, {k: sum(r[name][k] for r in out) for k in ("basis_ok", "period_ok", "set_ok")}, "/", len(out))
print("guard fired", sum(r["guard"] for r in out), "t1_ok", sum(r["t1_ok"] for r in out))
(ROOT / "evaluation/results/carry_check_2026-12-06.jsonl").write_text(
    "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in out), encoding="utf-8")
