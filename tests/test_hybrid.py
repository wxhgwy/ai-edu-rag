"""RRF 融合单元测试。"""
from packages.rag.hybrid import rrf_fusion


def test_rrf_fusion_merges_both_lists():
    a = [{"id": 1, "content": "x", "score": 0.9}]
    b = [{"id": 2, "content": "y", "score": 5.0}]
    fused = rrf_fusion([a, b], k=60)
    assert len(fused) == 2


def test_rrf_fusion_ranks_common_item_first():
    a = [{"id": 2, "content": "y"}, {"id": 1, "content": "x"}]
    b = [{"id": 2, "content": "y"}, {"id": 1, "content": "x"}]
    fused = rrf_fusion([a, b], k=60)
    # id 2 在两路都排第一，融合后应排第一
    assert fused[0]["id"] == 2


def test_rrf_fusion_preserves_item_fields():
    a = [{"id": 7, "content": "c", "meta": {"source_file": "a.md"}}]
    fused = rrf_fusion([a], k=60)
    assert fused[0]["meta"]["source_file"] == "a.md"
    assert fused[0]["score"] > 0


def test_weighted_rrf_lets_heavier_channel_win():
    """权重只影响单路条目的排序；两路都出现的条目不管理应排在前面。"""
    vec = [{"id": 1, "content": "向量首选"}, {"id": 2, "content": "向量次选"}]
    bm25 = [{"id": 3, "content": "BM25 首选"}, {"id": 2, "content": "BM25 次选"}]
    fused = rrf_fusion([vec, bm25], k=10, weights=[2.0, 1.0])
    order = [f["id"] for f in fused]
    # id 2 两路都命中，融合后应排第一
    assert order[0] == 2
    # 只在 BM25 排第一的 id 3 被 2 倍权重的向量首选 id 1 压过
    assert order.index(1) < order.index(3)
