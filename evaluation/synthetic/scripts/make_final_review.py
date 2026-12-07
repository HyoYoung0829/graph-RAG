"""남은 사람 확인 페이지를 만든다(2026-12-06). 근거 대조는 AI끼리 했으므로 사람은 세 가지만 본다:
질문 의도에 맞나, 읽기 쉬운가, 업무에 쓸 만한가.

대상
- 정답 11개: AI가 검수 메모를 반영해 다시 쓴 9개(s1-4·s1-6·s1-8·s2-1·s2-2·s2-3·s2-7·s3-4·s3-5),
  AI만 확인한 s1-7, 사람과 AI 판정이 갈린 s2-8. s3-1은 사람이 이미 확인했으므로 넣지 않는다.
- 조직 정보 v1까지 넣어 바뀐 정답 1개(s1-6, 2026-12-07 추가).
- 기준선 채점의 경계 판정 3개(rrf s1-2·s2-6, vector s1-5): 채점이 맞는지.

사용: python evaluation/synthetic/scripts/make_final_review.py
입력: 평가 세트(실제+합성 v0 정답), v0/answers.jsonl(고치기 전), v0/revised/*.json, v0/review.json(지난 검수),
      v0/checks/05_crosscheck.json(Claude 대조), 기준선 답과 채점 결과
출력: evaluation/synthetic/v0/review_final.html (저장소에 올리지 않는다). 결과는 "결과 내려받기"로 review_final.json.
"""
import html
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
V0 = ROOT / "evaluation/synthetic/v0"
RESULTS = ROOT / "evaluation/results"
V1 = ROOT / "evaluation/synthetic/v1"
V1_IDS = ["s1-6"]
GOLD_IDS = ["s1-4", "s1-6", "s1-7", "s1-8", "s2-1", "s2-2", "s2-3", "s2-7", "s2-8", "s3-4", "s3-5"]
BOUNDARY = [("rrf", "s1-2"), ("rrf", "s2-6"), ("vector", "s1-5")]
VERDICT_NAME = {"correct": "정답", "partial": "부분 정답", "wrong": "오답"}
METHOD_NAME = {"rrf": "키워드+벡터 섞기(rrf)", "vector": "벡터 검색"}


def jl(path):
    return [json.loads(l) for l in open(path, encoding="utf-8") if l.strip()]


def esc(s):
    return html.escape(str(s or ""))


def para(text):
    """답 글: '답:/근거:/참고' 줄을 나눠 보여 준다."""
    out = []
    for line in str(text or "").splitlines():
        if not line.strip():
            continue
        head, _, rest = line.partition(":")
        if head in ("답", "근거") or head.startswith("참고"):
            out.append(f'<p><b class="tag">{esc(head)}</b> {esc(rest.strip())}</p>')
        else:
            out.append(f"<p>{esc(line)}</p>")
    return "".join(out)


def radio(name, options):
    return "".join(f'<label class="opt"><input type="radio" name="{name}" value="{esc(v)}"> {esc(v)}</label>' for v in options)


def main():
    gold = {r["id"]: r for r in jl(ROOT / "evaluation/datasets/rail_scenario_final_synthetic_v0.jsonl")}
    before = {r["id"]: r for r in jl(V0 / "answers.jsonl")}
    revised = {p.stem: json.load(open(p, encoding="utf-8")) for p in (V0 / "revised").glob("*.json")}
    past = {r["id"]: r for r in json.load(open(V0 / "review.json", encoding="utf-8"))["items"]}
    cross = json.load(open(V0 / "checks/05_crosscheck.json", encoding="utf-8"))["items"]
    runs = {(r["method"], r["id"]): r for r in jl(RESULTS / "answers_final_answer-v2_2026-12-05.jsonl") if "method" in r}
    judged = json.load(open(RESULTS / "answers_final_answer-v2_2026-12-05_judged.json", encoding="utf-8"))["items"]

    cards = []
    for n, qid in enumerate(GOLD_IDS, 1):
        g = gold[qid]
        rv = g.get("review", {})
        prev_q = gold[g["follows"]]["question"] if g.get("follows") else ""
        why = {"AI 수정, 사람 확인 전": "지난 검수 메모를 반영해 AI가 다시 썼습니다. 다시 쓴 답을 처음 봅니다.",
               "AI만 확인": "지난 검수에서 빈칸으로 남았습니다. AI 대조만 거쳤습니다.",
               "사람·AI 판정 다름": "지난 검수에서는 '그대로 씀'을 골랐는데, AI 대조는 고치자고 했습니다. 둘 중 하나로 정해 주세요."}
        extra = []
        if qid in revised:
            r = revised[qid]
            if r.get("note_applied"):
                extra.append(f'<div class="box"><b>무엇을 고쳤나</b><p>{esc(r["note_applied"])}</p></div>')
            extra.append(f'<details><summary>고치기 전 정답 보기</summary>{para(before.get(qid, {}).get("answer"))}</details>')
        note = rv.get("human_note") or past.get(qid, {}).get("note")
        if note:
            extra.append(f'<div class="box mine"><b>지난번 남기신 메모</b><p>{esc(note)}</p></div>')
        c = cross.get(qid)
        if c and c.get("level") in ("fix", "check"):
            pts = "".join(f"<li>{esc(p)}</li>" for p in c.get("points", []))
            extra.append(f'<div class="box ai"><b>AI 대조 의견</b><p>{esc(c.get("summary"))}</p><ul>{pts}</ul></div>')
        cards.append(f"""
<section class="card" data-id="{qid}" data-kind="gold">
  <h2><span class="num">{n}</span> {qid} · {esc(g["question"])}</h2>
  <p class="why">{esc(why.get(rv.get("status"), ""))}</p>
  <dl class="meta"><dt>기준일</dt><dd>{esc(g["as_of"])}</dd><dt>상황</dt><dd>{esc(g["scenario"])}</dd>
  {f'<dt>앞 질문</dt><dd>{esc(prev_q)}</dd>' if prev_q else ''}</dl>
  <div class="answer"><b>지금 정답</b>{para(g["answer"])}</div>
  {''.join(extra)}
  <div class="ask">
    <div><span>질문 의도에 맞나</span>{radio(qid + "-intent", ["맞음", "조금 어긋남", "틀림"])}</div>
    <div><span>읽기 쉬운가</span>{radio(qid + "-read", ["쉬움", "보통", "어려움"])}</div>
    <div><span>업무에 쓸 만한가</span>{radio(qid + "-use", ["쓸 만함", "보통", "못 씀"])}</div>
    <div><span>이 정답을</span>{radio(qid + "-verdict", ["그대로 씀", "고쳐서 씀", "버림"])}</div>
    <textarea name="{qid}-note" placeholder="고칠 점이나 의견(선택)"></textarea>
  </div>
</section>""")

    # v1(조직 기본 정보)까지 넣어 답이 바뀐 질문. 근거 대조는 AI 둘이 했다(v1/checks/v1_answer_crosscheck.json).
    v1 = {r["id"]: r for r in jl(ROOT / "evaluation/datasets/rail_scenario_final_synthetic_v1.jsonl")}
    v1_cross = json.load(open(V1 / "checks/v1_answer_crosscheck.json", encoding="utf-8"))
    for n, qid in enumerate(V1_IDS, len(GOLD_IDS) + 1):
        g, key = v1[qid], f"v1-{qid}"
        diffs = "".join(f"<li>{esc(d['point'])}</li>" for d in v1_cross["disagreements"] if d["id"] == qid)
        cards.append(f"""
<section class="card" data-id="{key}" data-kind="gold-v1">
  <h2><span class="num">{n}</span> {qid} (조직 정보 v1까지) · {esc(g["question"])}</h2>
  <p class="why">업무분장표·비상연락망·인사발령(합성 v1)을 넣으면 답이 바뀝니다. 이름·연락처·날짜는 AI 둘이 원문과 대조했습니다(고칠 곳 0).</p>
  <dl class="meta"><dt>기준일</dt><dd>{esc(g["as_of"])}</dd><dt>상황</dt><dd>{esc(g["scenario"])}</dd></dl>
  <div class="answer"><b>지금 정답</b>{para(g["answer"])}</div>
  <details><summary>v1 넣기 전(v0) 정답 보기</summary>{para(g.get("v0_answer"))}</details>
  {f'<div class="box ai"><b>AI 사이 의견 차이</b><ul>{diffs}</ul></div>' if diffs else ''}
  <div class="ask">
    <div><span>질문 의도에 맞나</span>{radio(key + "-intent", ["맞음", "조금 어긋남", "틀림"])}</div>
    <div><span>읽기 쉬운가</span>{radio(key + "-read", ["쉬움", "보통", "어려움"])}</div>
    <div><span>업무에 쓸 만한가</span>{radio(key + "-use", ["쓸 만함", "보통", "못 씀"])}</div>
    <div><span>이 정답을</span>{radio(key + "-verdict", ["그대로 씀", "고쳐서 씀", "버림"])}</div>
    <textarea name="{key}-note" placeholder="고칠 점이나 의견(선택)"></textarea>
  </div>
</section>""")

    for n, (method, qid) in enumerate(BOUNDARY, len(GOLD_IDS) + len(V1_IDS) + 1):
        g, run, j = gold[qid], runs[(method, qid)], judged[f"{method}/{qid}"]
        key = f"{method}-{qid}"
        real = next(x for x in jl(ROOT / "evaluation/datasets/rail_scenario_final.jsonl") if x["id"] == qid)
        cards.append(f"""
<section class="card" data-id="{key}" data-kind="judge">
  <h2><span class="num">{n}</span> 채점 확인 · {METHOD_NAME[method]} · {qid} · {esc(g["question"])}</h2>
  <p class="why">AI 채점자가 '{VERDICT_NAME[j["correct"]]}'으로 채점하면서 애매하다고 적었습니다: “{esc(j["note"])}”. 사람이 보기에 어느 쪽이 맞는지 골라 주세요.</p>
  <dl class="meta"><dt>기준일</dt><dd>{esc(g["as_of"])}</dd><dt>상황</dt><dd>{esc(g["scenario"])}</dd></dl>
  <div class="answer"><b>정답 (실제 보고서만 쓴 기준선용)</b>{para(real.get("answer"))}</div>
  <div class="answer sys"><b>시스템 답</b>{para(run["turns"][-1]["text"])}</div>
  <div class="ask">
    <div><span>이 답은</span>{radio(key + "-grade", ["정답", "부분 정답", "오답"])}</div>
    <textarea name="{key}-note" placeholder="이유(선택)"></textarea>
  </div>
</section>""")

    page = f"""<!doctype html><html lang="ko"><meta charset="utf-8"><title>남은 사람 확인 {len(cards)}개</title>
<style>
body{{font-family:"Pretendard","Apple SD Gothic Neo","Malgun Gothic",sans-serif;background:#f6f5f2;color:#1d1d1b;margin:0;line-height:1.65}}
header{{position:sticky;top:0;background:#fff;border-bottom:1px solid #e3e0d9;padding:14px 28px;display:flex;gap:16px;align-items:center;z-index:2}}
header h1{{font-size:17px;margin:0;flex:1}} header .prog{{font-size:13px;color:#666}}
button{{font:inherit;padding:7px 14px;border-radius:8px;border:0;background:#1d1d1b;color:#fff;cursor:pointer}}
main{{max-width:860px;margin:0 auto;padding:20px 28px 80px}}
.intro{{background:#fff;border-radius:14px;padding:16px 20px;border:1px solid #e3e0d9;font-size:14px}}
.card{{background:#fff;border-radius:14px;padding:18px 22px;margin:18px 0;border:1px solid #e3e0d9}}
.card.done{{border-color:#4a8f5b}} h2{{font-size:16px;margin:0 0 6px}} .num{{display:inline-block;min-width:24px;color:#999}}
.why{{font-size:13px;color:#8a5a00;background:#fff7e6;border-radius:8px;padding:6px 10px;margin:6px 0 10px}}
.meta{{display:grid;grid-template-columns:70px 1fr;gap:2px 10px;font-size:13px;color:#555;margin:0 0 10px}} .meta dd{{margin:0}}
.answer{{background:#f3f6fa;border-radius:10px;padding:10px 14px;font-size:14.5px}} .answer.sys{{background:#f4f1fa;margin-top:8px}}
.answer p{{margin:6px 0}} .tag{{display:inline-block;min-width:64px;color:#345}}
.box{{border-left:3px solid #9bb;padding:4px 12px;margin:10px 0;font-size:13.5px}} .box p{{margin:3px 0}}
.box.mine{{border-color:#4a8f5b}} .box.ai{{border-color:#c08a2e}}
details{{font-size:13.5px;margin:8px 0;color:#555}} summary{{cursor:pointer}}
.ask{{margin-top:12px;border-top:1px dashed #ddd;padding-top:10px;font-size:14px}}
.ask div{{display:flex;flex-wrap:wrap;gap:4px 14px;align-items:center;margin:4px 0}} .ask span{{min-width:130px;font-weight:600}}
.opt{{cursor:pointer}} textarea{{width:100%;min-height:52px;margin-top:6px;font:inherit;font-size:13.5px;border:1px solid #ddd;border-radius:8px;padding:6px 8px;box-sizing:border-box}}
</style>
<header><h1>남은 사람 확인 · 정답 {len(GOLD_IDS)}개 + v1 정답 {len(V1_IDS)}개 + 채점 {len(BOUNDARY)}개</h1><span class="prog" id="prog"></span><button id="dl">결과 내려받기</button></header>
<main>
<div class="intro"><p><b>보실 것은 세 가지뿐입니다.</b> 질문 의도에 맞나, 읽기 쉬운가, 업무에 쓸 만한가. 답의 문장이 서류에 있는지는 AI 두 개가 이미 원문과 대조했으니 보지 않으셔도 됩니다.</p>
<p>고른 것은 이 브라우저에 바로 저장됩니다. 다 고르시면 위의 <b>결과 내려받기</b>로 받은 <code>review_final.json</code>을 <code>evaluation/synthetic/v0/</code>에 두시면 됩니다.</p></div>
{''.join(cards)}
</main>
<script>
const KEY="review_final_v1";const st=JSON.parse(localStorage.getItem(KEY)||"{{}}");
const inputs=[...document.querySelectorAll("input,textarea")];
inputs.forEach(el=>{{const v=st[el.name];if(el.type==="radio")el.checked=v===el.value;else if(v)el.value=v;
 el.addEventListener(el.type==="radio"?"change":"input",()=>{{st[el.name]=el.value;localStorage.setItem(KEY,JSON.stringify(st));mark()}})}});
function mark(){{let d=0;const cs=[...document.querySelectorAll(".card")];cs.forEach(c=>{{const need=[...new Set([...c.querySelectorAll("input[type=radio]")].map(x=>x.name))];
 const ok=need.every(n=>st[n]);c.classList.toggle("done",ok);if(ok)d++}});document.getElementById("prog").textContent=`${{d}} / ${{cs.length}} 완료`}}
mark();
document.getElementById("dl").onclick=()=>{{const items=[...document.querySelectorAll(".card")].map(c=>{{const id=c.dataset.id,o={{id,kind:c.dataset.kind}};
 Object.keys(st).filter(k=>k.startsWith(id+"-")).forEach(k=>o[k.slice(id.length+1)]=st[k]);return o}});
 const b=new Blob([JSON.stringify({{reviewed_at:new Date().toISOString().slice(0,10),items}},null,2)],{{type:"application/json"}});
 const u=URL.createObjectURL(b);const l=document.createElement("a");l.href=u;l.download="review_final.json";l.click();URL.revokeObjectURL(u)}};
</script></html>"""
    out = V0 / "review_final.html"
    out.write_text(page, encoding="utf-8")
    print(f"{out} · 카드 {len(cards)}개")


if __name__ == "__main__":
    main()
