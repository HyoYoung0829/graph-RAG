"""05 정답 검수 페이지를 만든다. 검사 순서(질문 읽기 → 문장마다 원문 확인 → 치명 실수 → 질문에 맞는가 → 판정)대로 보여 준다.

사용: python evaluation/synthetic/scripts/make_review.py
입력: v0/answers.jsonl, 질문 세트, v0/config.json, v0/docs/*.md,
      v0/checks/05_claims.json(문장별 근거 위치), v0/checks/05_crosscheck.json(Claude 대조), 인제스트 청크(쪽 정보)
출력: evaluation/synthetic/v0/review.html (크롬·엣지로 연다. 저장소에는 올리지 않는다)

실제 보고서는 변환한 글을 보여 주지 않고 원본 PDF를 해당 쪽으로 연다. 위치(절 이름)와 찾을 낱말만 알려 준다.
합성 문서는 원본이 마크다운이므로 페이지 안에서 보여 주고 찾을 낱말을 표시한다.
검수 결과는 브라우저에 저장되고, "결과 내려받기"로 review.json을 받아 evaluation/synthetic/v0/에 둔다.
"""
import csv
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
V0 = ROOT / "evaluation/synthetic/v0"
INGEST = ROOT / "data/processed/ingest"


def page_info(board_ids):
    """board_id → (pdf sha, {pdf 쪽: {"printed": 인쇄 쪽 번호들}})"""
    files = json.load(open(INGEST / "manifest.json", encoding="utf-8"))["files"]
    sha = {f["board_id"]: f["sha256"] for f in files.values()}
    out = {}
    for b in board_ids:
        path = INGEST / f"chunk/{sha.get(b)}.chunk-v1.jsonl"
        if b not in sha or not path.exists():
            continue
        pages = {}
        for line in open(path, encoding="utf-8"):
            c = json.loads(line)
            printed = c["printed_pages"]
            printed = json.loads(printed.replace("'", '"')) if isinstance(printed, str) else printed
            for p in range(int(c["page_start"]), int(c["page_end"]) + 1):
                info = pages.setdefault(p, {"printed": []})
                for x in printed:
                    if str(x) not in info["printed"]:
                        info["printed"].append(str(x))
        out[b] = (sha[b], pages)
    return out


def main():
    qs = [json.loads(l) for l in open(ROOT / "evaluation/datasets/rail_scenario_final.jsonl", encoding="utf-8")]
    answers = {r["id"]: r for r in map(json.loads, open(V0 / "answers.jsonl", encoding="utf-8"))}
    cfg = json.load(open(V0 / "config.json", encoding="utf-8"))
    claims = json.load(open(V0 / "checks/05_claims.json", encoding="utf-8"))["questions"]
    cross_path = V0 / "checks/05_crosscheck.json"
    cross = json.load(open(cross_path, encoding="utf-8")) if cross_path.exists() else {"items": {}, "levels": {}}
    meta = {r["board_id"]: r for r in csv.DictReader(open(ROOT / "docs/research/report_metadata.csv", encoding="utf-8-sig"))}

    docs = {}
    for c in cfg["chains"]:
        for d in c["docs"]:
            path = V0 / f"docs/{d['doc_id']}.md"
            if d.get("skipped") or not path.exists():
                continue
            docs[d["doc_id"]] = {"chain": c["chain_id"], "kind": d["kind"], "date": d["date"], "agency": c["agency"],
                                 "pattern": c["pattern"], "noise": [n["type"] for n in d.get("noise", [])],
                                 "text": path.read_text(encoding="utf-8")}

    needed = {}
    for cl in claims.values():
        for c in cl:
            for e in c.get("ev", []):
                if "board" in e:
                    needed.setdefault(e["board"], set()).add(int(e["page"]))
    info = page_info(needed)
    rel = os.path.relpath(ROOT, V0).replace(os.sep, "/")
    reports = {}
    for b, ps in needed.items():
        sha, pages = info.get(b, (None, {}))
        reports[b] = {"pdf": f"{rel}/data/processed/ingest/pdf/{sha}.pdf" if sha else None,
                      "title": meta.get(b, {}).get("filename", b),
                      "pages": {p: pages.get(p, {"printed": []}) for p in ps}}

    data = {"questions": qs, "answers": answers, "docs": docs, "reports": reports, "claims": claims,
            "cross": cross, "root": rel}
    html = TEMPLATE.replace("__DATA__", json.dumps(data, ensure_ascii=False).replace("</", "<\\/"))
    (V0 / "review.html").write_text(html, encoding="utf-8")
    n = sum(len(v) for v in claims.values())
    print(f"질문 {len(qs)}개, 문장 {n}개, 합성 문서 {len(docs)}건, 실제 보고서 {len(reports)}건 → {(V0 / 'review.html').relative_to(ROOT)}")


TEMPLATE = r"""<!DOCTYPE html>
<html lang="ko"><head><meta charset="utf-8"><title>정답 검수</title>
<style>
:root{--bg:#f4f4f1;--card:#fff;--line:#e2e2dc;--ink:#1f1f1f;--mute:#6b6b6b;--accent:#2457a6;--ok:#2e7d4f;
--warn:#a8710a;--warnbg:#fff6e0;--bad:#b3261e;--badbg:#fdecea;--synth:#7a4fb5;--synthbg:#f3edfb;--real:#2457a6;--realbg:#eaf0fa}
*{box-sizing:border-box}
body{margin:0;font:16px/1.75 "Pretendard","Malgun Gothic","Apple SD Gothic Neo",sans-serif;background:var(--bg);color:var(--ink)}
button{font:inherit;cursor:pointer}
header{position:fixed;top:0;left:0;right:0;height:56px;z-index:10;background:#1f1f1f;color:#fff;display:flex;align-items:center;gap:18px;padding:0 20px}
header h1{font-size:17px;margin:0;font-weight:700}
#prog{font-size:14px;color:#cfcfcf;flex:1}
header label{font-size:14px;color:#ddd}
header button{background:#fff;color:#1f1f1f;border:0;border-radius:6px;padding:6px 14px;font-size:14px}
aside{position:fixed;top:56px;bottom:0;left:0;width:270px;overflow:auto;background:#fafaf8;border-right:1px solid var(--line);padding:14px 10px 40px}
aside h4{margin:16px 8px 6px;font-size:13px;color:var(--mute);font-weight:600}
aside a{display:flex;gap:8px;align-items:flex-start;padding:7px 10px;border-radius:8px;text-decoration:none;color:var(--ink);font-size:14px;line-height:1.45}
aside a:hover{background:#efefea}aside a.cur{background:#e3e9f5}
aside .id{font-weight:700;min-width:36px}aside .qq{flex:1;color:#444}
aside .dot{width:10px;height:10px;border-radius:50%;margin-top:5px;background:#d5d5cf;flex:none}
.dot.ok{background:var(--ok)}.dot.fix{background:var(--warn)}.dot.wrong{background:var(--bad)}
aside .cx{font-size:11px;font-weight:700;padding:0 5px;border-radius:4px;margin-top:2px;flex:none}
.cx.fix{color:var(--bad);background:var(--badbg)}.cx.check{color:var(--warn);background:var(--warnbg)}
main{margin:56px 0 0 270px;padding:28px 36px 120px}
.wrap{max-width:920px;margin:0 auto}
.top{margin-bottom:18px}.top .tags{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:8px}
.tag{font-size:13px;padding:2px 10px;border-radius:999px;background:#e9e9e4;color:#444}
.tag.ch{background:#1f1f1f;color:#fff}
.asof{display:inline-block;background:var(--warnbg);color:#6b4a00;border:1px solid #f0d58c;border-radius:8px;padding:6px 12px;font-size:15px}
.step{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:22px 26px;margin:0 0 18px}
.step h2{display:flex;align-items:center;gap:12px;margin:0 0 4px;font-size:19px}
.step h2 .n{width:30px;height:30px;border-radius:50%;background:#1f1f1f;color:#fff;font-size:15px;display:flex;align-items:center;justify-content:center;flex:none}
.step .how{color:var(--mute);font-size:14.5px;margin:0 0 16px 42px}
.qbig{font-size:21px;font-weight:700;margin:6px 0 14px}
.scn{color:#444;margin:0 0 12px}
.kv{display:grid;grid-template-columns:120px 1fr;gap:6px 14px;font-size:15px}.kv b{color:var(--mute);font-weight:600}
.answer{background:#f7f7f4;border-radius:10px;padding:14px 18px;margin:0 0 18px;white-space:pre-wrap}
.claim{border:1px solid var(--line);border-radius:12px;padding:16px 18px;margin:0 0 14px}
.claim.yes{border-color:#9fd0b2;background:#fbfefc}.claim.no{border-color:#ec9a93;background:#fffafa}
.claim .ct{display:flex;gap:10px;font-weight:600;margin-bottom:10px}.claim .ct .i{color:var(--mute);min-width:22px}
.ev{display:flex;flex-wrap:wrap;align-items:center;gap:8px 12px;padding:10px 12px;border-radius:10px;margin:8px 0;font-size:14.5px}
.ev.real{background:var(--realbg)}.ev.synth{background:var(--synthbg)}.ev.meta{background:#eef0ee}
.ev .src{font-weight:700;font-size:12.5px;padding:1px 8px;border-radius:999px;color:#fff}
.ev.real .src{background:var(--real)}.ev.synth .src{background:var(--synth)}.ev.meta .src{background:#5b6b5b}
.ev .nm{font-weight:600}.ev .where{flex-basis:100%;color:#333}
.ev .find{flex-basis:100%;display:flex;align-items:center;gap:8px;flex-wrap:wrap}
code{font-family:inherit;background:#fff;border:1px solid #d9d9d2;border-radius:6px;padding:1px 8px;font-weight:700}
.btn{border:1px solid #c9c9c1;background:#fff;border-radius:8px;padding:4px 12px;font-size:14px;color:var(--ink);text-decoration:none;display:inline-block}
.btn.pri{background:var(--accent);border-color:var(--accent);color:#fff}
.btn.sm{padding:1px 8px;font-size:12.5px}
.hint{font-size:14.5px;color:#333;background:#f7f7f4;border-radius:10px;padding:10px 12px}
.note{font-size:13.5px;color:#7a5a00;background:var(--warnbg);border-radius:8px;padding:8px 12px;margin-top:8px}
.choice{display:flex;gap:8px;margin-top:12px;flex-wrap:wrap}
.choice button{border:1px solid #c9c9c1;background:#fff;border-radius:999px;padding:5px 16px;font-size:14.5px}
.choice button.on.g{background:var(--ok);border-color:var(--ok);color:#fff}
.choice button.on.r{background:var(--bad);border-color:var(--bad);color:#fff}
.choice button.on.y{background:var(--warn);border-color:var(--warn);color:#fff}
.chk{display:flex;gap:12px;align-items:flex-start;padding:10px 0;border-top:1px solid var(--line);cursor:pointer}.chk:first-of-type{border-top:0}
.chk input{width:20px;height:20px;margin-top:4px;flex:none}.chk small{display:block;color:var(--mute);font-size:14px}
.cmp{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-bottom:12px}
.cmp>div{border-radius:10px;padding:12px 14px;font-size:15px}.cmp .o{background:#f1f0eb}.cmp .w{background:#eef5ef}
.cmp h3{margin:0 0 4px;font-size:13.5px;color:var(--mute)}
.box{border-radius:10px;padding:10px 14px;font-size:14.5px;margin:8px 0}.box.why{background:#eef1f7}.box.unc{background:var(--warnbg)}
.box b{display:block;font-size:13.5px;color:var(--mute)}
textarea{width:100%;min-height:90px;font:inherit;font-size:15px;padding:10px 12px;border:1px solid #c9c9c1;border-radius:10px;margin-top:10px}
.sugg{font-size:14px;color:var(--bad);margin-top:6px}
details.claude{margin-top:14px;border:1px dashed #c9c9c1;border-radius:10px;padding:8px 14px;font-size:14.5px}
details.claude summary{cursor:pointer;color:var(--mute)}details.claude ul{margin:6px 0;padding-left:20px}
.navbtm{display:flex;justify-content:space-between;margin-top:10px}
#drawer{position:fixed;top:56px;right:0;bottom:0;width:min(760px,55vw);background:#fff;border-left:1px solid var(--line);box-shadow:-8px 0 24px rgba(0,0,0,.08);
 transform:translateX(105%);transition:transform .18s;z-index:20;display:flex;flex-direction:column}
#drawer.open{transform:none}
#drawer .dh{padding:14px 20px;border-bottom:1px solid var(--line);display:flex;gap:12px;align-items:flex-start}
#drawer .dh .t{flex:1}#drawer .dh .t b{font-size:16px}#drawer .dh .t div{font-size:13.5px;color:var(--mute)}
#drawer .db{overflow:auto;padding:16px 22px 60px;font-size:15px;line-height:1.7}
#drawer .db p{margin:0 0 6px;white-space:pre-wrap}
#drawer table{border-collapse:collapse;width:100%;margin:10px 0;font-size:14px}
#drawer td,#drawer th{border:1px solid #ddd;padding:6px 8px;vertical-align:top;text-align:left}
#drawer th{background:#f4f4f1}
#drawer tr.hit td{background:#fff7d6}
mark{background:#ffd84d;padding:0 2px;border-radius:3px}
.synthflag{background:var(--synthbg);color:var(--synth);font-size:13px;padding:6px 10px;border-radius:8px;margin-bottom:10px}
</style></head><body>
<header><h1>정답 검수</h1><span id="prog"></span>
<label><input type="checkbox" id="onlyChanged"> 바뀐 질문만</label>
<button id="dl">결과 내려받기</button></header>
<aside id="side"></aside>
<main><div class="wrap" id="main"></div></main>
<div id="drawer"><div class="dh"><div class="t" id="dt"></div><button class="btn" id="dclose">닫기 ✕</button></div><div class="db" id="db"></div></div>
<script>
const D=__DATA__;
const KEY="review-05-v1";let LS=null;try{LS=window.localStorage;LS.getItem(KEY)}catch(e){LS=null}
const store=LS?JSON.parse(LS.getItem(KEY)||"{}"):{};
const save=()=>{if(LS)LS.setItem(KEY,JSON.stringify(store));side();prog()};
const st=id=>store[id]=store[id]||{claims:{},mist:{}};
const esc=s=>String(s??"").replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const GROUP={s1:"상황 1 · 새 사고 직후",s2:"상황 2 · 새 설비 도입 검토",s3:"상황 3 · 분기 안전회의"};
const KIND={plan:"개선조치 계획서",regulation:"규정 개정 공문",maintenance:"정비 일지",inspection:"점검표"};
const NOISE={no_ref:"번호 누락",abbrev:"약칭",wrong:"번호·날짜 오기",old_name:"옛 기관 이름"};
const PAT={complete:"완결",cut:"끊김",fail_retry:"실패 후 재조치",merged:"두 사고 묶음",regulation:"규정 개정 동반"};
const BEH={abstain_suggest:"모른다고 답하고, 필요한 자료를 안내해야 한다.",answer:"근거를 들어 답해야 한다.",
 partial_answer_state_gap:"아는 만큼만 답하고, 모르는 부분은 모른다고 밝혀야 한다.",evidence_no_assertion:"근거는 보여 주되, 단정하면 안 된다."};
const MIST=[["mix","다른 사고와 섞지 않았다","다른 사고의 서류나 수치를 이 사고 이야기처럼 쓰지 않았는지"],
 ["impl","안 한 권고를 했다고 하지 않았다","계획만 있거나 일부만 한 것을 '이행됐다·해결됐다'고 쓰지 않았는지"],
 ["assert","근거 없이 단정하지 않았다","원문에 없는 내용을 사실처럼 말하지 않았는지"]];
let cur=null;

function shortTitle(t){return String(t).replace(/\(?\d{6}\)?\s*조사\s*보고서.*$/,"").replace(/조사\s*보고서.*$/,"").replace(/^\d{6}\s*/,"").slice(0,42)}
function side(){const only=document.getElementById("onlyChanged").checked;let h="",g="";
 for(const q of D.questions){const a=D.answers[q.id]||{};if(only&&!a.changed)continue;const k=q.id.split("-")[0];
  if(k!==g){h+=`<h4>${GROUP[k]||k}</h4>`;g=k}
  const v=(store[q.id]||{}).verdict||"";const cx=(D.cross.items||{})[q.id];
  const cxm=cx&&cx.level!=="ok"?`<span class="cx ${cx.level}">${cx.level==="fix"?"고칠 곳":"확인"}</span>`:"";
  h+=`<a href="#${q.id}" class="${q.id===cur?"cur":""}"><span class="dot ${v}"></span><span class="id">${q.id}</span><span class="qq">${esc(q.question)}${a.changed?" <b style='font-size:12px'>· 바뀜</b>":""}</span>${cxm}</a>`}
 document.getElementById("side").innerHTML=h}
function prog(){const done=D.questions.filter(q=>(store[q.id]||{}).verdict).length;
 document.getElementById("prog").textContent=`${D.questions.length}개 중 ${done}개 판정`+(LS?"":" · 이 창에서는 자동 저장이 안 됩니다. 크롬·엣지로 여세요")}

const fs=e=>String(e.find||"").split(" | ").filter(Boolean);
function evHtml(e){
 if(e.board){const r=D.reports[e.board]||{pages:{}};const pi=r.pages[e.page]||{printed:[]};
  const pr=pi.printed.length===1?` (종이에 찍힌 쪽번호 ${pi.printed[0]})`:"";
  return `<div class="ev real"><span class="src">실제 보고서</span><span class="nm">${esc(e.board)} · ${esc(shortTitle(r.title))}</span>
   ${r.pdf?`<a class="btn pri" href="${r.pdf}#page=${e.page}" target="_blank">PDF ${e.page}쪽 열기</a>`:"<span>PDF 없음</span>"}
   <div class="where">📍 PDF 뷰어 <b>${e.page}쪽</b>${pr} · ${esc(e.where)}</div>
   <div class="find">🔎 찾을 낱말 ${fs(e).map(f=>`<code>${esc(f)}</code><button class="btn sm" data-copy="${esc(f)}">복사</button>`).join(" ")}<span style="color:#666;font-size:13px">PDF에서 Ctrl+F로 찾기</span></div></div>`}
 if(e.doc){const d=D.docs[e.doc];if(!d)return `<div class="ev synth">문서 없음: ${esc(e.doc)}</div>`;
  return `<div class="ev synth"><span class="src">합성 문서</span><span class="nm">${esc(KIND[d.kind]||d.kind)} · ${d.date}</span>
   <button class="btn pri" data-doc="${esc(e.doc)}" data-find="${esc(e.find)}">문서 열기</button>
   <div class="where">📍 ${esc(e.where)}</div>
   <div class="find">🔎 찾을 낱말 ${fs(e).map(f=>`<code>${esc(f)}</code>`).join(" ")}<span style="color:#666;font-size:13px">문서를 열면 노란색으로 표시됩니다</span></div></div>`}
 if(e.file){return `<div class="ev meta"><span class="src">목록 파일</span><span class="nm">${esc(e.file)}</span>
   <a class="btn" href="${D.root}/${e.file}" target="_blank">파일 열기</a><div class="where">📍 ${esc(e.where)}</div></div>`}
 return ""}

function choice(name,opts,val){return `<div class="choice">`+opts.map(([v,l,c])=>`<button data-set="${name}" data-v="${v}" class="${c} ${val===v?"on":""}">${l}</button>`).join("")+`</div>`}

function render(id){const q=D.questions.find(x=>x.id===id)||D.questions[0];cur=q.id;const a=D.answers[q.id]||{};const s=st(q.id);
 const cl=D.claims[q.id]||[];const cx=(D.cross.items||{})[q.id];
 const claimHtml=cl.map((c,i)=>{const v=s.claims[i];const cls=v==="yes"?"yes":v==="no"?"no":"";
  const body=c.kind==="fact"?c.ev.map(evHtml).join(""):`<div class="hint">✔ 확인할 것: ${esc(c.hint)}</div>`;
  const opts=c.kind==="fact"?[["yes","원문과 같다","g"],["no","다르거나 원문에 없다","r"]]:[["yes","맞다","g"],["no","아니다","r"]];
  return `<div class="claim ${cls}"><div class="ct"><span class="i">${i+1}</span><span>${esc(c.text)}</span></div>${body}
   ${c.note?`<div class="note">💡 Claude 메모: ${esc(c.note)}</div>`:""}${choice("claim:"+i,opts,v)}</div>`}).join("");
 const nNo=Object.values(s.claims).filter(v=>v==="no").length;
 const idx=D.questions.findIndex(x=>x.id===q.id);const prev=D.questions[idx-1],next=D.questions[idx+1];
 document.getElementById("main").innerHTML=`
 <div class="top"><div class="tags"><span class="tag">${GROUP[q.id.split("-")[0]]}</span><span class="tag">${q.id}</span>${a.changed?'<span class="tag ch">합성 문서로 정답이 바뀜</span>':'<span class="tag">정답 그대로</span>'}</div>
  <span class="asof">📅 기준일 <b>${q.as_of}</b> · 이 날짜까지 나온 자료만 쓸 수 있습니다</span></div>

 <section class="step"><h2><span class="n">1</span>질문 읽기</h2><p class="how">누가, 언제, 무엇을 묻는지 먼저 봅니다.</p>
  <div class="scn">${esc(q.scenario)}</div><div class="qbig">“${esc(q.question)}”</div>
  <div class="kv"><b>바라는 답 방식</b><span>${esc(BEH[q.expected_behavior]||q.expected_behavior)}</span>
  ${q.notes?`<b>질문 메모</b><span>${esc(q.notes)}</span>`:""}</div></section>

 <section class="step"><h2><span class="n">2</span>새 정답의 문장마다 원문 확인</h2>
  <p class="how">문장마다 근거를 열어 같은 내용이 있는지 봅니다. 실제 보고서는 PDF가 해당 쪽으로 열리니 ‘찾을 낱말’을 Ctrl+F로 찾으세요.</p>
  <div class="answer">${esc(a.answer)}</div>${claimHtml||"<p>나눌 문장이 없습니다.</p>"}</section>

 <section class="step"><h2><span class="n">3</span>무서운 실수 3가지</h2><p class="how">2단계를 마친 뒤, 아래 셋이 없으면 체크합니다.</p>
  ${MIST.map(([k,t,d])=>`<label class="chk"><input type="checkbox" data-mist="${k}" ${s.mist[k]?"checked":""}><span><b>${t}</b><small>${d}</small></span></label>`).join("")}</section>

 <section class="step"><h2><span class="n">4</span>질문에 맞는 답인가</h2><p class="how">질문에 필요한 말을 했는지, 관계없는 말을 섞지 않았는지 봅니다. 기존 정답과 비교하면 쉽습니다.</p>
  <div class="cmp"><div class="o"><h3>기존 정답 (실제 보고서만)</h3>${esc(q.answer)}</div><div class="w"><h3>새 정답 (실제 + 합성)</h3>${esc(a.answer)}</div></div>
  ${a.reason?`<div class="box why"><b>정답이 바뀐 이유 (정답 작성 AI의 설명)</b>${esc(a.reason)}</div>`:""}
  ${(a.uncertain_links||[]).length?`<div class="box unc"><b>불확실한 연결 (정답 작성 AI가 남김)</b>${a.uncertain_links.map(esc).join("<br>")}</div>`:""}
  ${choice("fit",[["ok","질문에 맞게 답했다","g"],["no","빠졌거나 관계없는 말이 있다","r"]],s.fit)}</section>

 <section class="step"><h2><span class="n">5</span>판정</h2><p class="how">위 결과를 보고 고릅니다. 고칠 곳이 있으면 메모에 무엇을 어떻게 고칠지 적습니다.</p>
  ${choice("verdict",[["ok","맞음","g"],["fix","고칠 곳 있음","y"],["wrong","틀림","r"]],s.verdict)}
  ${(nNo||s.fit==="no")?`<div class="sugg">2·4단계에서 문제를 표시했습니다(문장 ${nNo}개${s.fit==="no"?", 질문에 안 맞음":""}). ‘고칠 곳 있음’ 이상이 맞을 수 있습니다.</div>`:""}
  <textarea data-note placeholder="예: 3번 문장은 질문과 관계없으니 빼기 / 12량은 합성 문서 범위라고 밝히기">${esc(s.note||"")}</textarea>
  ${cx?`<details class="claude"><summary>Claude 대조 결과 보기 (내 판단을 먼저 하고 열어 보세요) · ${esc((D.cross.levels||{})[cx.level]||cx.level)}</summary><b>${esc(cx.summary)}</b><ul>${cx.points.map(t=>"<li>"+esc(t)+"</li>").join("")}</ul></details>`:""}</section>

 <div class="navbtm">${prev?`<a class="btn" href="#${prev.id}">← ${prev.id}</a>`:"<span></span>"}${next?`<a class="btn pri" href="#${next.id}">다음 ${next.id} →</a>`:"<span></span>"}</div>`;
 side()}

function md(t,finds){const hl=s=>{let x=esc(s);for(const f of finds){if(!f)continue;x=x.split(esc(f)).join(`<mark>${esc(f)}</mark>`)}return x.replace(/\*\*(.+?)\*\*/g,"<b>$1</b>")};
 const L=t.split("\n");let o=[],tb=null;
 const flush=()=>{if(tb){o.push("<table>"+tb.join("")+"</table>");tb=null}};
 for(const l of L){if(/^\s*\|/.test(l)){if(/^\s*\|[\s:|-]+\|\s*$/.test(l))continue;
   const cells=l.trim().replace(/^\||\|$/g,"").split("|").map(c=>c.trim());const hit=finds.some(f=>f&&l.includes(f));
   if(!tb){tb=[`<tr>${cells.map(c=>"<th>"+hl(c)+"</th>").join("")}</tr>`]}else tb.push(`<tr class="${hit?"hit":""}">${cells.map(c=>"<td>"+hl(c)+"</td>").join("")}</tr>`);continue}
  flush();if(l.trim())o.push(`<p>${hl(l)}</p>`)}
 flush();return o.join("")}
function openDoc(id,find){const d=D.docs[id];
 document.getElementById("dt").innerHTML=`<b>${esc(KIND[d.kind]||d.kind)} · ${d.date}</b><div>${esc(id)} · ${esc(d.agency)} · 진행 모양 ${esc(PAT[d.pattern]||d.pattern)} · 일부러 넣은 흠: ${d.noise.map(n=>NOISE[n]||n).join(", ")||"없음"}</div>`;
 document.getElementById("db").innerHTML=`<div class="synthflag">실험용으로 만든 가상 사내 문서입니다. 번호 오기·약칭 같은 흠은 일부러 넣은 것입니다.</div>`+md(d.text,String(find).split(" | "));
 document.getElementById("drawer").classList.add("open");
 const m=document.querySelector("#db mark");if(m)m.scrollIntoView({block:"center"})}

function go(id){document.getElementById("drawer").classList.remove("open");render(id);window.scrollTo(0,0);try{history.replaceState(null,"","#"+id)}catch(_){}}
document.addEventListener("click",e=>{const t=e.target;const a=t.closest('a[href^="#"]');if(a){e.preventDefault();go(a.getAttribute("href").slice(1));return}
 if(t.dataset.doc){openDoc(t.dataset.doc,t.dataset.find);return}
 if(t.id==="dclose"){document.getElementById("drawer").classList.remove("open");return}
 if(t.dataset.copy!==undefined){const v=t.dataset.copy;(navigator.clipboard?navigator.clipboard.writeText(v):Promise.reject()).then(()=>{t.textContent="복사됨"},()=>{prompt("복사하세요",v)});setTimeout(()=>t.textContent="복사",1200);return}
 if(t.dataset.set){const s=st(cur);const [k,i]=t.dataset.set.split(":");const v=t.dataset.v;const y=window.scrollY;
  if(k==="claim"){s.claims[i]=s.claims[i]===v?undefined:v}else{s[k]=s[k]===v?undefined:v}save();render(cur);window.scrollTo(0,y)}});
document.addEventListener("change",e=>{const t=e.target;if(t.id==="onlyChanged"){side();return}
 if(t.dataset.mist){st(cur).mist[t.dataset.mist]=t.checked;save()}});
document.addEventListener("input",e=>{if(e.target.dataset.note!==undefined){st(cur).note=e.target.value;if(LS)LS.setItem(KEY,JSON.stringify(store))}});
document.addEventListener("keydown",e=>{if(e.key==="Escape")document.getElementById("drawer").classList.remove("open")});
window.addEventListener("hashchange",()=>{document.getElementById("drawer").classList.remove("open");render(location.hash.slice(1));window.scrollTo(0,0)});
document.getElementById("dl").onclick=()=>{const out={reviewed_at:new Date().toISOString().slice(0,10),
 items:D.questions.filter(q=>store[q.id]).map(q=>{const s=store[q.id];const cl=D.claims[q.id]||[];
  return {id:q.id,changed:!!(D.answers[q.id]||{}).changed,verdict:s.verdict||null,note:s.note||"",fit:s.fit||null,
   mistakes_checked:s.mist,claims:cl.map((c,i)=>({text:c.text,result:s.claims[i]||null}))}})};
 const b=new Blob([JSON.stringify(out,null,1)],{type:"application/json"});const u=URL.createObjectURL(b);
 const l=document.createElement("a");l.href=u;l.download="review.json";l.click();URL.revokeObjectURL(u)};
prog();render(location.hash.slice(1)||D.questions[0].id);
</script></body></html>
"""

if __name__ == "__main__":
    main()
