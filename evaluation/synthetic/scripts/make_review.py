"""05 정답 검수용 페이지를 만든다. 질문, 기존 정답, 새 정답, 근거 원문을 한 화면에 나란히 놓는다.

사용: python evaluation/synthetic/scripts/make_review.py
입력: v0/answers.jsonl, 질문 세트, v0/config.json, v0/docs/*.md, 인제스트 청크(실제 보고서 페이지 원문)
출력: evaluation/synthetic/v0/review.html (브라우저로 연다. 저장소에는 올리지 않는다)

검수 결과(맞음·고칠 곳·틀림, 메모)는 브라우저에 저장되고, "결과 내려받기"로 review.json을 받는다.
받은 파일은 evaluation/synthetic/v0/review.json에 둔다.
"""
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
V0 = ROOT / "evaluation/synthetic/v0"
INGEST = ROOT / "data/processed/ingest"


def page_texts(board_ids):
    """board_id → {pdf_page: 그 페이지에 걸친 청크 본문}. 청크가 여러 페이지에 걸치면 각 페이지에 모두 넣는다."""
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
            for p in range(int(c["page_start"]), int(c["page_end"]) + 1):
                pages.setdefault(p, []).append(f"[{c['section_path']}]\n{c['text']}")
        out[b] = {"sha": sha[b], "pages": {p: "\n\n".join(t) for p, t in pages.items()}}
    return out


def main():
    qs = [json.loads(l) for l in open(ROOT / "evaluation/datasets/rail_scenario_final.jsonl", encoding="utf-8")]
    answers = {r["id"]: r for r in map(json.loads, open(V0 / "answers.jsonl", encoding="utf-8"))}
    cfg = json.load(open(V0 / "config.json", encoding="utf-8"))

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
    for q in qs:
        a = answers.get(q["id"], {})
        for e in q.get("evidence", []) + q.get("supporting_evidence", []) + a.get("evidence", []):
            if isinstance(e, dict):
                needed.setdefault(e["board_id"], set()).add(int(e["pdf_page"]))
    texts = page_texts(needed)
    reports = {}
    rel = os.path.relpath(INGEST / "pdf", V0).replace(os.sep, "/")
    for b, ps in needed.items():
        t = texts.get(b)
        reports[b] = {"pdf": f"{rel}/{t['sha']}.pdf" if t else None,
                      "pages": {p: (t["pages"].get(p, "(이 페이지에 청크 없음)") if t else "(원문 없음)") for p in ps}}

    cross_path = V0 / "checks/05_crosscheck.json"
    cross = json.load(open(cross_path, encoding="utf-8")) if cross_path.exists() else {"items": {}}
    data = {"questions": qs, "answers": answers, "docs": docs, "reports": reports, "cross": cross}
    html = TEMPLATE.replace("__DATA__", json.dumps(data, ensure_ascii=False).replace("</", "<\\/"))
    (V0 / "review.html").write_text(html, encoding="utf-8")
    print(f"질문 {len(qs)}개, 합성 문서 {len(docs)}건, 실제 보고서 {len(reports)}건 → {(V0 / 'review.html').relative_to(ROOT)}")


TEMPLATE = r"""<!DOCTYPE html>
<html lang="ko"><head><meta charset="utf-8"><title>05 정답 검수</title>
<style>
:root{--bg:#f6f6f4;--card:#fff;--line:#ddd;--ink:#222;--mute:#666;--old:#f1efe9;--new:#eaf3ec;--warn:#fff4dc;--bad:#fbe9e7}
*{box-sizing:border-box}body{margin:0;font:15px/1.6 "Pretendard","Malgun Gothic",sans-serif;background:var(--bg);color:var(--ink)}
header{position:sticky;top:0;z-index:5;background:#222;color:#fff;padding:10px 20px;display:flex;gap:16px;align-items:center;flex-wrap:wrap}
header h1{font-size:16px;margin:0}header label{font-size:14px}header button{font:inherit;font-size:14px;padding:4px 12px;cursor:pointer}
#prog{font-size:14px;color:#ccc}
nav{display:flex;gap:6px;flex-wrap:wrap;padding:10px 20px;background:#fff;border-bottom:1px solid var(--line)}
nav a{font-size:13px;padding:2px 8px;border:1px solid var(--line);border-radius:4px;text-decoration:none;color:var(--ink)}
nav a.changed{font-weight:700}nav a.ok{background:var(--new)}nav a.fix{background:var(--warn)}nav a.wrong{background:var(--bad)}
main{max-width:1500px;margin:0 auto;padding:16px 20px 80px}
.q{scroll-margin-top:110px;background:var(--card);border:1px solid var(--line);border-radius:8px;margin:0 0 24px;padding:16px 20px}
.q h2{margin:0 0 4px;font-size:18px}.tag{display:inline-block;font-size:12px;padding:1px 6px;border-radius:3px;background:#eee;margin-right:4px;color:#444}
.tag.ch{background:#2d6a4f;color:#fff}.scn{color:var(--mute);font-size:14px;margin:6px 0}.ask{font-size:17px;font-weight:600;margin:8px 0 12px}
.cols{display:grid;grid-template-columns:1fr 1fr;gap:14px}.col{border-radius:6px;padding:10px 14px}.old{background:var(--old)}.new{background:var(--new)}
.col h3{margin:0 0 6px;font-size:14px;color:var(--mute)}.col p{margin:0 0 8px;white-space:pre-wrap}
ul.ev{margin:4px 0;padding-left:18px;font-size:14px}.ev a{cursor:pointer;color:#1d4e89;text-decoration:underline}
.box{margin:10px 0;padding:8px 12px;border-radius:6px;font-size:14px}.unc{background:var(--warn)}.cx{border:1px solid #ccc;background:#fff}.cx.fix{border-color:#c0392b;background:#fdf1ef}.cx.check{border-color:#d4a017;background:#fffaf0}.cx.ok{border-color:#7a9;background:#f4faf6}.cx ul{margin:4px 0 0;padding-left:18px}nav a .m{font-size:11px;margin-left:3px}.why{background:#eef1f6}
.box b{display:block;margin-bottom:2px}
details{scroll-margin-top:110px;margin:8px 0;border:1px solid var(--line);border-radius:6px;background:#fafafa}summary{cursor:pointer;padding:6px 10px;font-size:14px}
.doc{padding:4px 14px 12px;font-size:13.5px;white-space:pre-wrap;max-height:560px;overflow:auto}.doc table{border-collapse:collapse;white-space:normal;margin:6px 0}
.doc td,.doc th{border:1px solid #ccc;padding:3px 6px;vertical-align:top;font-size:13px}.doc th{background:#f0f0f0}
.meta{font-size:12px;color:var(--mute);padding:0 14px}
.verdict{margin-top:14px;padding-top:12px;border-top:1px dashed var(--line);display:flex;gap:14px;align-items:flex-start;flex-wrap:wrap}
.verdict label{font-size:14px;cursor:pointer}.verdict textarea{flex:1;min-width:320px;min-height:54px;font:inherit;font-size:14px;padding:6px}
.hl{background:#ffe08a}
@media(max-width:900px){.cols{grid-template-columns:1fr}}
</style></head><body>
<header><h1>05 정답 검수 (합성 문서 v0)</h1>
<label><input type="checkbox" id="onlyChanged" checked> 바뀐 질문만</label>
<span id="prog"></span><span style="font-size:12px;color:#ccc">● 고칠 곳 제안 ○ 확인 필요 (Claude 대조)</span>
<button id="dl">결과 내려받기</button></header>
<nav id="nav"></nav><main id="main"></main>
<script>
const D=__DATA__;
const KEY="review-05-v0";let LS=null;try{LS=window.localStorage;LS.getItem(KEY)}catch(e){LS=null}
const store=LS?JSON.parse(LS.getItem(KEY)||"{}"):{};
const KIND={plan:"개선조치 계획서",regulation:"규정 개정 공문",maintenance:"정비 일지",inspection:"점검표"};
const PAT={complete:"완결",cut:"끊김",fail_retry:"실패 후 재조치",merged:"두 사고 묶음",regulation:"규정 개정 동반"};
const NOISE={no_ref:"번호 누락",abbrev:"약칭",wrong:"번호·날짜 오기",old_name:"옛 기관 이름"};
const esc=s=>String(s).replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
function md(t){const L=t.split("\n");let o=[],tb=null;
 for(const l of L){if(/^\s*\|/.test(l)){if(/^\s*\|[\s:|-]+\|\s*$/.test(l))continue;const cells=l.trim().replace(/^\||\|$/g,"").split("|").map(c=>esc(c.trim()));
  if(!tb){tb=[];tb.push("<tr>"+cells.map(c=>"<th>"+c+"</th>").join("")+"</tr>")}else tb.push("<tr>"+cells.map(c=>"<td>"+c+"</td>").join("")+"</tr>");continue}
  if(tb){o.push("<table>"+tb.join("")+"</table>");tb=null}o.push(esc(l)+"\n")}
 if(tb)o.push("<table>"+tb.join("")+"</table>");return o.join("")}
function evLabel(e){if(typeof e==="string"){const d=D.docs[e];return d?`${e} · ${KIND[d.kind]||d.kind} · ${d.date}`:`${e} (문서 없음)`}
 return `보고서 ${e.board_id} p.${e.pdf_page}`}
function evKey(e){return typeof e==="string"?"d:"+e:`r:${e.board_id}:${e.pdf_page}`}
function evBody(e){if(typeof e==="string"){const d=D.docs[e];if(!d)return"<div class=doc>문서 없음</div>";
  return `<div class=meta>연쇄 ${d.chain} · ${esc(d.agency)} · 진행 모양 ${PAT[d.pattern]||d.pattern} · 넣은 흠: ${d.noise.map(n=>NOISE[n]||n).join(", ")||"없음"}</div><div class=doc>${md(d.text)}</div>`}
 const r=D.reports[e.board_id]||{pages:{}};const t=r.pages[e.pdf_page]||"(원문 없음)";
 const link=r.pdf?` · <a href="${r.pdf}#page=${e.pdf_page}" target="_blank">PDF 열기</a>`:"";
 return `<div class=meta>인제스트 청크 기준 페이지 본문${link}</div><div class=doc>${esc(t)}</div>`}
function evList(list,qid,side){if(!list||!list.length)return"<p style='color:#888'>근거 없음</p>";
 return "<ul class=ev>"+list.map(e=>`<li><a data-q="${qid}" data-k="${esc(evKey(e))}">${esc(evLabel(e))}</a></li>`).join("")+"</ul>"}
function chainDocs(a){const ch=new Set();(a.evidence||[]).forEach(e=>{if(typeof e==="string"&&D.docs[e])ch.add(D.docs[e].chain)});
 return Object.entries(D.docs).filter(([id,d])=>ch.has(d.chain)).sort((x,y)=>x[1].date.localeCompare(y[1].date)).map(([id])=>id)}
function render(){const only=document.getElementById("onlyChanged").checked;let html="",nav="";
 for(const q of D.questions){const a=D.answers[q.id]||{};if(only&&!a.changed)continue;const v=store[q.id]||{};
  const cx=(D.cross.items||{})[q.id];const CXL=(D.cross.levels||{});
  nav+=`<a href="#${q.id}" class="${a.changed?"changed ":""}${v.verdict||""}">${q.id}${cx&&cx.level!=="ok"?`<span class=m>${cx.level==="fix"?"●":"○"}</span>`:""}</a>`;
  const all=[...(a.evidence||[])];const seen=new Set(all.map(evKey));
  [...(q.evidence||[]),...(q.supporting_evidence||[])].forEach(e=>{if(!seen.has(evKey(e))){seen.add(evKey(e));all.push(e)}});
  chainDocs(a).forEach(id=>{if(!seen.has("d:"+id)){seen.add("d:"+id);all.push(id)}});
  html+=`<section class=q id="${q.id}"><h2>${q.id} ${a.changed?"<span class='tag ch'>바뀜</span>":"<span class=tag>그대로</span>"}
   <span class=tag>기준일 ${q.as_of}</span><span class=tag>답변 가능성 ${q.answerability}</span><span class=tag>${q.expected_behavior}</span></h2>
   <div class=scn>${esc(q.scenario)}</div><div class=ask>Q. ${esc(q.question)}</div>
   <div class=cols><div class="col old"><h3>기존 정답 (실제 보고서만)</h3><p>${esc(q.answer)}</p>${evList(q.evidence,q.id)}
     ${q.supporting_evidence&&q.supporting_evidence.length?"<h3>보조 근거</h3>"+evList(q.supporting_evidence,q.id):""}
     ${q.notes?`<div class="box why"><b>질문 메모</b>${esc(q.notes)}</div>`:""}</div>
    <div class="col new"><h3>새 정답 (실제 + 합성)</h3><p>${esc(a.answer||"(응답 없음)")}</p>${evList(a.evidence,q.id)}
     ${a.reason?`<div class="box why"><b>바뀐 이유</b>${esc(a.reason)}</div>`:""}
     ${(a.uncertain_links||[]).length?`<div class="box unc"><b>불확실한 연결</b>${a.uncertain_links.map(esc).join("<br>")}</div>`:""}</div></div>
   <h3 style="font-size:14px;margin:14px 0 4px">근거 원문 (새 정답 근거 → 기존 근거 → 같은 연쇄의 다른 문서 순)</h3>
   ${all.map(e=>`<details data-k="${esc(evKey(e))}"><summary>${esc(evLabel(e))}</summary>${evBody(e)}</details>`).join("")}
   ${cx?`<div class="box cx ${cx.level}"><b>Claude 대조: ${esc(CXL[cx.level]||cx.level)} · ${esc(cx.summary)}</b><ul>${cx.points.map(t=>"<li>"+esc(t)+"</li>").join("")}</ul></div>`:""}
   <div class=verdict data-q="${q.id}">
    <label><input type=radio name="v-${q.id}" value=ok ${v.verdict==="ok"?"checked":""}> 맞음</label>
    <label><input type=radio name="v-${q.id}" value=fix ${v.verdict==="fix"?"checked":""}> 고칠 곳 있음</label>
    <label><input type=radio name="v-${q.id}" value=wrong ${v.verdict==="wrong"?"checked":""}> 틀림</label>
    <textarea placeholder="메모: 무엇이 틀렸는지, 고친 답은 무엇인지">${esc(v.note||"")}</textarea></div></section>`}
 document.getElementById("main").innerHTML=html;document.getElementById("nav").innerHTML=nav;prog()}
function prog(){const ids=D.questions.filter(q=>(D.answers[q.id]||{}).changed).map(q=>q.id);
 const done=ids.filter(i=>store[i]&&store[i].verdict).length;document.getElementById("prog").textContent=`바뀐 질문 ${ids.length}개 중 ${done}개 검수`+(LS?"":" · 이 창에서는 자동 저장이 안 됨, 끝나면 꼭 내려받기")}
function save(){if(LS)LS.setItem(KEY,JSON.stringify(store));prog()}
document.addEventListener("change",e=>{const w=e.target.closest(".verdict");if(e.target.id==="onlyChanged")return render();if(!w)return;
 const q=w.dataset.q;store[q]=store[q]||{};if(e.target.type==="radio"){store[q].verdict=e.target.value;
  const a=document.querySelector(`nav a[href="#${q}"]`);if(a)a.className=((D.answers[q]||{}).changed?"changed ":"")+e.target.value}save()});
document.addEventListener("input",e=>{const w=e.target.closest(".verdict");if(!w||e.target.tagName!=="TEXTAREA")return;
 const q=w.dataset.q;store[q]=store[q]||{};store[q].note=e.target.value;save()});
document.addEventListener("click",e=>{const a=e.target.closest(".ev a");if(!a)return;
 const d=document.querySelector(`#${CSS.escape(a.dataset.q)} details[data-k="${CSS.escape(a.dataset.k)}"]`);
 if(d){d.open=true;d.scrollIntoView({behavior:"smooth",block:"start"});d.classList.add("hl");setTimeout(()=>d.classList.remove("hl"),1200)}});
document.getElementById("dl").onclick=()=>{const out={reviewed_at:new Date().toISOString().slice(0,10),items:D.questions.filter(q=>store[q.id]).map(q=>({id:q.id,changed:!!(D.answers[q.id]||{}).changed,...store[q.id]}))};
 const b=new Blob([JSON.stringify(out,null,1)],{type:"application/json"});const u=URL.createObjectURL(b);const l=document.createElement("a");l.href=u;l.download="review.json";l.click();URL.revokeObjectURL(u)};
render();
</script></body></html>
"""

if __name__ == "__main__":
    main()
