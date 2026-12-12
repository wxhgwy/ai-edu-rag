"""追问引擎的规则测试（纯规则，不加载模型）。"""
import pytest

from packages.agents.asking import build_clarifying_question, clarify, detect_course, detect_missing


@pytest.mark.parametrize(
    "question,expected",
    [
        ("TCP 三次握手的过程是怎样的？", "计算机网络"),
        ("Python 列表和元组有什么区别？", "Python程序设计"),
        ("快速排序的时间复杂度是多少？", "数据结构与算法"),
        ("FastAPI 里怎么定义一个依赖注入？", "产业项目"),
        ("今天福州天气怎么样", None),
    ],
)
def test_detect_course(question, expected):
    assert detect_course(question) == expected


def test_complete_question_needs_no_clarification():
    """课程、知识点、意图齐全的问题不该被追问。"""
    for q in (
        "TCP 三次握手的过程是怎样的？",
        "Python 列表和元组有什么区别？",
        "堆排序的实现步骤是怎样的？",
    ):
        assert detect_missing(q) == []
        assert clarify(q)["need_clarify"] is False
        assert build_clarifying_question(q) == ""


def test_vague_question_asks_for_course_first():
    """只说「这个报错怎么办」时，先问哪门课，一次只问一个槽位。"""
    reply = build_clarifying_question("这个报错怎么办")
    assert "哪门课" in reply
    assert "具体是哪一部分" not in reply


def test_bare_concept_asks_intent():
    """只抛一个名词（时间复杂度），追问想知道什么。"""
    reply = build_clarifying_question("时间复杂度")
    assert "定义与原理" in reply


def test_too_short_question_asks_course():
    assert "哪门课" in build_clarifying_question("帮我看看")


def test_clarify_structure():
    out = clarify("这个报错怎么办")
    assert out["need_clarify"] is True
    assert out["missing"] and "course" in out["missing"]
    assert out["question"].endswith("？")
