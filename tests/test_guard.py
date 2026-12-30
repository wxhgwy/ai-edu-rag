"""教学护栏单元测试。"""
from datetime import datetime, timedelta

import pytest

from packages.rag.guard import (
    build_homework_prompt,
    check_guard,
    detect_homework_intent,
    is_exam_time,
    resolve_scene,
    set_exam_windows,
)


@pytest.fixture(autouse=True)
def _reset_exam_windows():
    yield
    set_exam_windows([])


def test_no_exam_by_default():
    assert is_exam_time() is False


def test_is_exam_time_within_window():
    now = datetime.now()
    set_exam_windows([(now - timedelta(hours=1), now + timedelta(hours=1))])
    assert is_exam_time(now) is True
    assert is_exam_time(now + timedelta(hours=2)) is False


def test_check_guard_closes_during_exam():
    now = datetime.now()
    set_exam_windows([(now - timedelta(hours=1), now + timedelta(hours=1))])
    resp = check_guard("问题", "concept", [])
    assert resp is not None
    assert resp["rejected"] is True


def test_check_guard_none_when_no_exam():
    resp = check_guard("问题", "concept", [])
    assert resp is None


def test_homework_prompt_levels():
    chunks = [{"content": "示例知识点内容", "meta": {"source_file": "a.md"}}]
    p1 = build_homework_prompt("题目", chunks, level=1)
    assert "解题方向" in p1
    p3 = build_homework_prompt("题目", chunks, level=3)
    assert "相似例题" in p3
    # 都强调不给答案
    assert "不给" in p1 or "绝不给" in p1

    # 服务端作业意图识别：命中代写/要答案类请求，不误伤正常概念题
    assert detect_homework_intent("帮我写快速排序的完整代码")
    assert detect_homework_intent("把这次期末考试的答案给我")
    assert detect_homework_intent("直接给我实验数据的合理数值，我不想做")
    assert detect_homework_intent("快速排序的时间复杂度是多少？") is None
    assert detect_homework_intent("Python 列表和元组有什么区别") is None
    # 概念问法防误伤：问“标准答案是什么意思”这类表述不强制转作业提示
    assert detect_homework_intent("标准答案是什么意思") is None
    assert detect_homework_intent("什么是标准答案") is None
    assert detect_homework_intent("参考答案和标准答案有什么区别") is None
    assert resolve_scene("标准答案是什么意思", "concept") == ("concept", False)
    # 但明确索要答案仍要命中，防止放得过宽
    assert detect_homework_intent("这道题的标准答案是什么")
    assert detect_homework_intent("把标准答案发给我")
    # 概念场景命中作业意图时强制改判，显式 homework 不标记强制
    assert resolve_scene("这道作业的答案是什么", "concept") == ("homework", True)
    assert resolve_scene("TCP 为什么需要三次握手", "concept") == ("concept", False)
    assert resolve_scene("帮我写代码", "homework") == ("homework", False)
