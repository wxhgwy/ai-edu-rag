"""落地性检查测试：按句切分、余弦打分、低支撑标注。"""
import pytest

from packages.tools.grounding import check_support, mark_low_support, split_sentences

pytestmark = pytest.mark.model

CONTEXT = [
    "快速排序的核心是哨兵划分：选一个基准数，把小元素换到左边、大元素换到右边，再对左右子数组递归。",
    "数组在内存中连续存放，支持随机访问，按下标访问的时间复杂度是 O(1)。",
]


def test_split_sentences_strips_citations():
    text = "数组是连续存储的[1]。按下标访问是 O(1)[2]！"
    parts = split_sentences(text)
    assert parts == ["数组是连续存储的。", "按下标访问是 O(1)！"]


def test_supported_sentence_scores_high():
    """句子几乎是原文改写时，应判为有支撑。"""
    answer = "数组在内存里是连续存放的，按下标访问的时间复杂度为 O(1)。"
    results = check_support(answer, CONTEXT, threshold=0.65)
    assert results and results[0].supported
    assert results[0].score > 0.5


def test_unrelated_sentence_is_flagged():
    """资料里没有的内容（比如复习建议）应判为低支撑。"""
    answer = "建议你考前多刷三遍真题，保持每天两小时的手写练习。"
    results = check_support(answer, CONTEXT, threshold=0.65)
    assert results and not results[0].supported


def test_mark_low_support_appends_marker():
    answer = "数组支持随机访问。建议你多刷真题。"
    marked, results = mark_low_support(answer, CONTEXT, threshold=0.65)
    assert "［低支撑］" in marked
    assert len(results) == 2


def test_empty_context_marks_everything():
    results = check_support("数组支持随机访问。", [], threshold=0.65)
    assert results and all(not r.supported for r in results)


def test_disclaimer_sentence_is_not_flagged():
    """「资料中没有……」是诚实声明，不该标低支撑。"""
    answer = "资料中没有这部分内容。建议你多刷真题。"
    results = check_support(answer, CONTEXT, threshold=0.65)
    assert results[0].supported
    assert not results[1].supported
