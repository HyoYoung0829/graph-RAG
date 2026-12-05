"""평가 데이터셋의 형식과, 건수형 정답이 표지 정보 표에서 규칙대로 다시 나오는지 확인한다."""
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FINAL = ROOT / "evaluation/datasets/rail_scenario_final.jsonl"
META = {r["board_id"]: r for r in csv.DictReader(open(ROOT / "docs/research/report_metadata.csv", encoding="utf-8-sig"))}
SNAPSHOTS = json.loads((ROOT / "evaluation/datasets/corpus_snapshots.json").read_text(encoding="utf-8"))
BEHAVIOR = {"A": "answer", "B": "partial_answer_state_gap", "C": "abstain_suggest", "D": "evidence_no_assertion"}


def _rows():
    return [json.loads(line) for line in FINAL.read_text(encoding="utf-8").splitlines() if line.strip()]


def test_final_set_shape():
    rows = _rows()
    assert len(rows) == 21
    ids = [r["id"] for r in rows]
    assert len(set(ids)) == len(ids)
    for r in rows:
        assert r["split"] == "final"
        assert r["expected_behavior"] == BEHAVIOR[r["answerability"]]
        assert r["follows"] is None or r["follows"] in ids[:ids.index(r["id"])]
        corpus = set(SNAPSHOTS[r["corpus_id"]]["board_ids"])
        for e in r["evidence"] + r["supporting_evidence"]:
            assert e["board_id"] in corpus and e["pdf_page"] >= 1
            assert e["board_id"] not in r["unavailable_board_ids"], (r["id"], e)
        assert set(r["expected_reports"]) <= corpus - set(r["unavailable_board_ids"])
        if r["answerability"] == "C":  # 사내 자료가 필요하면 보고서 근거가 정답일 수 없다
            assert not r["evidence"] and not r["expected_reports"], r["id"]
            assert r["missing_internal_docs"], r["id"]
        elif r["answerability"] in "AB":  # 답할 수 있으면 근거가 있어야 한다
            assert r["evidence"] or r["expected_reports"], r["id"]


def test_synthetic_set_matches_final():
    """실제+합성 정답 세트는 같은 질문을 쓰고, 근거는 기준일에 볼 수 있는 실제 쪽과 합성 문서만 쓴다."""
    path = ROOT / "evaluation/datasets/rail_scenario_final_synthetic_v0.jsonl"
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    final = {r["id"]: r for r in _rows()}
    assert [r["id"] for r in rows] == list(final)
    cfg = json.loads((ROOT / "evaluation/synthetic/v0/config.json").read_text(encoding="utf-8"))
    dates = {d["doc_id"]: d["date"] for c in cfg["chains"] for d in c["docs"] if not d.get("skipped")}
    for r in rows:
        f = final[r["id"]]
        for k in ("question", "as_of", "scenario", "unavailable_board_ids", "fatal"):
            assert r[k] == f[k], (r["id"], k)
        assert r["expected_behavior"] == BEHAVIOR[r["answerability"]]
        assert r["answerability"] == f["answerability"] or r.get("answerability_change"), r["id"]
        corpus = set(SNAPSHOTS[r["corpus_id"]]["board_ids"])
        for e in r["evidence"]:
            assert e["board_id"] in corpus and e["pdf_page"] >= 1
            assert e["board_id"] not in r["unavailable_board_ids"], (r["id"], e)
        for d in r["synthetic_evidence"]:
            assert d in dates and dates[d] <= r["as_of"], (r["id"], d)
        for f in r["evidence_files"]:
            assert (ROOT / f).is_file(), (r["id"], f)
        if r["answerability"] in "AB":
            assert r["evidence"] or r["synthetic_evidence"] or r["evidence_files"] or r["expected_reports"], r["id"]
        assert r["answer"].strip() and r["review"]["status"]


def test_unavailable_reports_follow_as_of():
    for r in _rows():
        later = {b for b, m in META.items() if m["published_date"] and m["published_date"] > r["as_of"]}
        assert set(r["unavailable_board_ids"]) == later
    # 공개일이 빈 보고서는 어느 시점에서도 쓸 수 있다고 본다. 게시물 ID는 등록 순서이고, 빈 것 중 가장 늦은
    # 247538은 `제2021-6호` 보고서라 2021년에 공개됐다. 평가 시점(2025-11-06 이후)보다 앞선다.
    blank = [b for b, m in META.items() if not m["published_date"]]
    assert max(map(int, blank)) <= 247538


def _freight_derailments(since: str, until: str, as_of: str) -> list[str]:
    return sorted(b for b, m in META.items()
                  if m["freight"] == "True" and "탈선" in m["accident_type"]
                  and since <= m["accident_date"] <= until and m["published_date"] and m["published_date"] <= as_of)


def test_count_answers_follow_rules():
    rows = {r["id"]: r for r in _rows()}
    assert rows["s1-5"]["expected_reports"] == _freight_derailments("2020-11-06", "2025-11-06", "2025-11-06")
    assert rows["s2-4"]["expected_reports"] == _freight_derailments("2021-12-04", "2026-12-04", "2026-12-04")
    q3 = sorted(b for b, m in META.items() if "2026-07-01" <= m["published_date"] <= "2026-09-30")
    assert rows["s3-1"]["expected_reports"] == q3


def test_user_context_has_no_answer_hints():
    """검색어에 붙이는 사용자 상황에는 보고서 번호·권고 번호 같은 정답 단서가 없어야 한다."""
    import re
    ctx = json.loads((ROOT / "evaluation/datasets/rail_scenario_final_context.json").read_text(encoding="utf-8"))
    assert set(ctx["questions"]) == {r["id"] for r in _rows()}
    assert set(ctx["questions"].values()) == set(ctx["contexts"])
    for text in ctx["contexts"].values():
        assert not re.search(r"\d{6}|\d+\.\d+\.\d+", text), text


def test_dialogue_rules_cover_final_set():
    """대화 처리 채점 규칙: 21개 모두 있고, 되묻기는 질문 세트에 모호하다고 미리 적은 질문만, 이어받기는 앞 질문에서만."""
    dlg = json.loads((ROOT / "evaluation/datasets/rail_scenario_final_dialogue.json").read_text(encoding="utf-8"))
    rows = {r["id"]: r for r in _rows()}
    assert set(dlg["questions"]) == set(rows)
    for qid, rule in dlg["questions"].items():
        assert rule["behavior"] in dlg["behaviors"]
        if rule["behavior"] == "clarify":
            assert "모호" in rows[qid]["notes"] and rule["user_reply"], qid
        if rule["behavior"] == "carry_over":
            assert rows[qid]["follows"] == rule["from"], qid
