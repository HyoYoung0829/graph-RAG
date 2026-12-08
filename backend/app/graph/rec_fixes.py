"""권고 추출 보정 (2026-12-08). 원문을 사람이(Claude가 원문 조각을 읽고) 확인해 고친 것만 적는다.

번호 붙은 권고와 같은 보고서에 번호 없는 권고 노드가 22개(보고서 13건) 있었다. 원문을 보니 중복이 아니라 세 종류였다.
1. 사고 조사 중 긴급권고를 본문 앞에 다시 적은 것(10개): 이미 urgent=true로 맞게 들어가 있어 고치지 않는다.
2. 번호가 빠진 권고(10개): PDF 글자에서 번호가 빠졌다(앞뒤 조각에도 없음). 앞뒤 권고의 번호 순서로 정하고
   number_note에 '추정'을 남긴다.
3. 상위 권고의 '-' 세부 항목이 따로 뽑힌 것(2개): 상위 권고의 parts와 본문에 붙이고 노드는 만들지 않는다.
rec_id는 추출 순서로 정해지므로, 빼는 권고가 있어도 나머지 ID는 바뀌지 않는다.

같은 날 269328 두 가지(TEXTS, ADD): 각주가 끼어 잘린 4.2.1 본문을 원문대로 잇고, 추출이 놓친 긴급권고(2025-10-02)를
더한다. 긴급권고의 이행은 보고서 각주에 적힌 것이라 사내 문서 연결이 아니라 report_note로 둔다.
"""
from __future__ import annotations

NOTE = "원문 PDF 글자에서 번호가 빠져 앞뒤 권고의 번호 순서로 정함(추정)"

# rec_id → 추정 번호. 근거: 같은 보고서의 앞뒤 권고 번호(괄호 안).
NUMBERS: dict[str, str] = {
    "215514:R1": "4.1",      # 다음 권고 4.2~4.7
    "217588:R7": "4.2.1",    # 국가철도공단 절의 첫 권고(다음 공단 권고는 원문 표기 4.1.2, 그 뒤 4.3.1 국토교통부)
    "224353:R1": "4.1.1",    # 다음 4.1.2
    "224353:R3": "4.1.3",    # 앞 4.1.2. 본문에 '동력차 열차방호장치 일체조사' 문장이 이어 붙어 있음(4.1.4였을 수 있음)
    "227156:R3": "4.1.3",    # 앞 4.1.2(스프링 내구연한) 뒤에 번호 없이 이어진 문장들
    "227156:R4": "4.1.4",
    "227156:R5": "4.1.5",
    "227156:R6": "4.2.1",    # 다음 4.2.2
    "230104:R1": "4.1.1",    # 다음 4.1.2
    "230392:R2": "4.2.1",    # 앞 4.1.1, 다음 4.2.2
}

# 세부 항목 rec_id → 상위 권고 rec_id. 근거: 원문 '4.1.5 … 아래 내용이 잘 지켜지도록 … - 작업 전 안전교육은 … - 선로차단작업의 …'
SUB_ITEMS: dict[str, str] = {
    "249653:R6": "249653:R5",
    "249653:R7": "249653:R5",
}


S269328 = "da757d1d00d98ae49596af36c32fec7b12f992125620b195b9c9725b95d49eb6:chunk-v1:"

# 본문 보정. 269328 4.2.1은 111쪽 각주 33)이 권고 가운데 끼어 추출이 머리말과 ①을 잃고 ②부터 저장했고,
# 113쪽으로 넘어간 ⑨도 빠졌다. 원문 조각 0239(머리말·①), 0240(②~⑨ 앞), 0241(⑨ 끝)을 이어 적는다.
_R4_PARTS = [
    "열차운행선로 인접 작업 및 철도차량에 대해 다음과 같이 관련 제도 및 규정 등을 개선·보완하여 반영할 것 "
    "①「선로작업계획협의서」에 작성 시 작업자의 이동 경로 및 선로 출입 문 위치를 도식화하여 포함하도록 하고, "
    "현장 적정성을 검토 후 작업을 승인하도록 관련 절차를 강화할 것",
]
TEXTS: dict[str, dict] = {
    "269328:R4": {"head": _R4_PARTS, "tail": "⑨ 철도차량 경적이 정상 성능을 발휘할 수 있도록 경적 음향 성능 관리에 관한 "
                                              "운영 및 유지보수 단계의 기준을 마련하여 차량 정비 시행 지 침 등에 반영할 것",
                  "chunk_id": S269328 + "0239", "page": 111},
}

# 추출이 놓친 긴급권고. 보고서 본문 앞머리에 "…을 긴급 권고33)한 바 있으며"로 적혀 있고(조각 0237),
# 각주 33)에 이행 기록이 있다(조각 0239). 새 노드는 기존 권고 뒤 번호로 붙여 다른 rec_id가 바뀌지 않게 한다.
ADD: dict[str, list[dict]] = {
    "269328": [{
        "rec_id": "269328:R10", "local": "urgent-2025-10-02", "number": "", "urgent": True, "page": 111,
        "text": "작업장으로의 이동 또는 상례작업 시 위험지역 바깥쪽에 작업자 이동통로가 없는 경우에는 차단작업 승인 절차 "
                "준수하거나 열차 운행을 통제한 후 이동(작업)할 수 있도록 개선 방안을 마련하여 시행할 것",
        "chunk_id": S269328 + "0237", "to": [{"name": "한국철도공사", "raw": "한국철도공사", "note": ""}],
        "issued": "2025-10-02",
        "report_note": "보고서 각주 33): 위원회 권고에 따라 위험지역 내 모든 점검 및 작업은 차단작업으로 시행하도록 개선 시행"
                       "(한국철도공사 안전분석처-1528, 2025.11.05.)",
        "report_note_chunk": S269328 + "0239",
    }],
}


# 하나로 묶여 뽑힌 권고 → 원문 번호들. 229654는 이미지 PDF라 OCR 글자에서 '4.1.1.'~'4.1.4.'가 지워져, 추출이
# 네 권고를 parts 넷인 권고 하나로 묶었다. 원문 39쪽(PDF 43쪽)을 그림으로 보고 번호를 확인했다(2026-12-08).
# 첫 권고는 원래 rec_id를 쓰고, 나머지는 그 보고서의 다음 번호를 받는다. 원인 연결은 묶인 권고의 것을 나눠 받는다.
SPLIT: dict[str, list[str]] = {"229654:R1": ["4.1.1", "4.1.2", "4.1.3", "4.1.4"]}
SPLIT_NOTE = "OCR 글자에서 번호가 빠져 하나로 묶여 뽑힌 권고를 원문 쪽 그림으로 확인해 나눔"


def split_ids(recs: list[dict]) -> dict[str, list[str]]:
    """묶인 rec_id → 나눈 rec_id 목록(첫째는 원래 ID)."""
    out, nxt = {}, max((int(r["rec_id"].rsplit(":R", 1)[1]) for r in recs), default=0)
    for r in recs:
        nums = SPLIT.get(r["rec_id"])
        if nums and len(r["parts"]) == len(nums):
            board = r["rec_id"].split(":")[0]
            ids = [r["rec_id"]]
            for _ in nums[1:]:
                nxt += 1
                ids.append(f"{board}:R{nxt}")
            out[r["rec_id"]] = ids
    return out


def apply(recs: list[dict]) -> list[dict]:
    """report_rows가 만든 권고 행에 보정을 적용한다(번호 채우기, 세부 항목을 상위 권고에 붙이기)."""
    splits = split_ids(recs)
    split = []
    for r in recs:
        for rid, num, part in zip(splits.get(r["rec_id"], ()), SPLIT.get(r["rec_id"], ()), r["parts"]):
            split.append({**r, "rec_id": rid, "number": num, "number_note": SPLIT_NOTE, "text": part, "parts": [part]})
        if r["rec_id"] not in splits:
            split.append(r)
    recs = split
    by_id = {r["rec_id"]: r for r in recs}
    out = []
    for r in recs:
        if r["rec_id"] in SUB_ITEMS and SUB_ITEMS[r["rec_id"]] in by_id:
            parent = by_id[SUB_ITEMS[r["rec_id"]]]
            parent["parts"] = list(parent["parts"]) + [r["text"]]
            parent["text"] = parent["text"] + "\n- " + r["text"]
            continue
        if r["rec_id"] in NUMBERS and not r["number"]:
            r = {**r, "number": NUMBERS[r["rec_id"]], "number_note": NOTE}
        if (fix := TEXTS.get(r["rec_id"])) and not r["parts"][0].startswith(fix["head"][0][:20]):
            parts = fix["head"] + list(r["parts"]) + [fix["tail"]]
            r = {**r, "parts": parts, "text": " ".join(parts), "chunk_id": fix["chunk_id"], "page": fix["page"]}
        out.append(r)
    board = recs[0]["rec_id"].split(":")[0] if recs else ""
    have = {r["rec_id"] for r in out}
    out += [{**a, "parts": [a["text"]]} for a in ADD.get(board, []) if a["rec_id"] not in have]
    return out
