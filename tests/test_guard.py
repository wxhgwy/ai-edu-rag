"""教学护栏单元测试。"""
from datetime import datetime, timedelta

import pytest

from packages.rag.guard import build_homework_prompt, check_guard, is_exam_time, set_exam_windows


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
