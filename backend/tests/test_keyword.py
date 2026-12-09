from app.retrieval.keyword import KeywordIndex, Tokenizer, place_names


def test_weighted_rrf_preserves_default_and_combines_rankings():
    import pytest
    from app.retrieval.hybrid import rrf
    from app.retrieval.keyword import Hit

    bm = [Hit("only_bm", 1, 1), Hit("both", 1, 2)]
    vec = [Hit("only_vec", 1, 1), Hit("both", 1, 2)]
    assert [x.chunk_id for x in rrf(bm, vec)] == [x.chunk_id for x in rrf(bm, vec, weights=(1, 1))]
    assert [x.chunk_id for x in rrf(bm, vec, weights=(0.5, 1))] == ["both", "only_vec", "only_bm"]
    with pytest.raises(ValueError):
        rrf(bm, vec, weights=(0.5,))


def test_place_names():
    titles = ["한국철도공사 중앙선 도담역 구내 화물열차 탈선사고", "충북선 도안-증평역 간 열차 충돌사고"]
    names = place_names(titles)
    assert "도담역" in names and "중앙선" in names and "충북선" in names
    assert "증평역" in names


def test_user_word_keeps_place_whole():
    tok = Tokenizer(["도담역"])
    assert "도담역" in tok("도담역에서 탈선했다")
    assert "도담역" in tok("도담역 구내 사고")


def test_keyword_index_ranks_exact_match_first():
    idx = KeywordIndex(["a", "b", "c"],
                       ["마모판이 없어 화차가 탈선했다", "기관사가 신호를 확인했다", "선로 점검 주기"],
                       ["도담역"])
    hits = idx.search("마모판 탈선")
    assert hits[0].chunk_id == "a"
    assert idx.search("은는이가") == []


def test_rrf_rewards_agreement():
    from app.retrieval.hybrid import rrf
    from app.retrieval.keyword import Hit
    a = [Hit("x", 9.0, 1), Hit("y", 5.0, 2)]
    b = [Hit("y", 0.9, 1), Hit("z", 0.8, 2)]
    fused = rrf(a, b, k=3)
    assert [h.chunk_id for h in fused] == ["y", "x", "z"]
    assert [h.rank for h in fused] == [1, 2, 3]


def test_keyword_exclude_fills_k_from_rest():
    idx = KeywordIndex(["a", "b", "c"], ["탈선 탈선 탈선", "탈선 탈선", "탈선"])
    hits = idx.search("탈선", k=2, exclude=frozenset({"a"}))
    assert [h.chunk_id for h in hits] == ["b", "c"]
    assert [h.rank for h in hits] == [1, 2]


def test_answer_parse_handles_fences_and_bad_output():
    from app.answer.prompt import parse
    ok = parse('```json\n{"action": "clarify", "clarify_question": "차량인가요?", "citations": [1, "2"]}\n```')
    assert ok["action"] == "clarify" and ok["text"] == "차량인가요?" and ok["citations"] == [1, 2]
    ans = parse('{"action": "answer", "answer": "있다", "basis": "155296 p.5", "note": "", "citations": [1]}')
    assert ans["text"] == "답: 있다\n근거: 155296 p.5"
    assert parse("그냥 문장")["action"] == "invalid"
    assert parse('{"action": "maybe", "answer": "x"}')["action"] == "invalid"
