"""知识图谱的结构与检索行为测试（不依赖重排模型，跑得快）。"""
import pytest

from packages.rag.graph import get_kg, graph_search

pytestmark = pytest.mark.db


@pytest.fixture(scope="module")
def kg():
    return get_kg()


def test_structure_is_consistent(kg):
    """前置边必须指向本课程内存在的概念。"""
    for cid, node in kg.nodes.items():
        for pid in node.get("prereq", []):
            assert pid in kg.nodes, f"{cid} 的前置概念不存在：{pid}"
            assert kg.nodes[pid]["course"] == node["course"], f"{cid} 与 {pid} 跨课程"


def test_every_concept_maps_to_files(kg):
    """每个概念都要能映射到至少一个语料文件，否则图谱节点是空壳。"""
    for cid in kg.nodes:
        assert kg.files_of(cid), f"{cid} 没有对应的语料文件"


def test_match_prefers_longer_alias(kg):
    """「二叉搜索树」应命中更具体的概念，而不是被「树」抢走。"""
    matched = kg.match("二叉搜索树怎么删除节点")
    assert matched[0] == "dsa.bst"


def test_expand_includes_prerequisites(kg):
    """问到快速排序时，前置的排序与递归概念应一起进入约束链。"""
    expansion = kg.expand("快速排序的基准数应该怎么选")
    assert "dsa.quicksort" in expansion["matched"]
    assert "dsa.sorting" in expansion["prereqs"]
    assert "dsa.recursion" in expansion["prereqs"]


def test_unknown_question_has_no_constraint(kg):
    """图谱没覆盖的问题不应被约束，交给全库检索。"""
    expansion = kg.expand("今天福州天气怎么样")
    assert expansion["matched"] == []
    assert expansion["files"] == []


@pytest.mark.model
def test_graph_search_returns_top_k(kg):
    """图谱路参与融合后仍返回指定条数，且带概念链信息。"""
    results = graph_search("二分查找的前提条件是什么", top_k=3, rerank=False)
    assert len(results) == 3
    assert all("kg_chain" in r for r in results)
