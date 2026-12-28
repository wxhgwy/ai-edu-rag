"""BM25 检索集成测试（依赖数据库已有 chunk 数据）。"""
import pytest
from packages.rag.bm25 import Bm25Retriever

pytestmark = pytest.mark.db


def test_bm25_rebuild_and_search():
    retriever = Bm25Retriever()  # 构造时即 rebuild
    results = retriever.search("排序算法", top_k=3)
    assert isinstance(results, list)
    for x in results:
        assert set(x) >= {"id", "content", "meta", "score"}
        assert isinstance(x["score"], float)
