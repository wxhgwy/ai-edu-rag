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
