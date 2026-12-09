from app.retrieval.rerank_experiment import parse_ranking


def test_ranking_requires_ten_unique_in_range_integer_indices():
    assert parse_ranking('{"ranked": [10,9,8,7,6,5,4,3,2,1]}', 30) == list(range(10, 0, -1))
    assert parse_ranking('{"ranked": [1,1,2,3,4,5,6,7,8,9]}', 30) == []
    assert parse_ranking('{"ranked": [1,2,3,4,5,6,7,8,9,31]}', 30) == []
    assert parse_ranking('{"ranked": [true,2,3,4,5,6,7,8,9,10]}', 30) == []
    assert parse_ranking('invalid', 30) == []
