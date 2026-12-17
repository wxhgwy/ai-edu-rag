"""学生端点赞/点踩反馈接口测试：写入临时文件，不污染 data/feedback.jsonl。"""
import json

import pytest
from fastapi.testclient import TestClient

from app.main import app
from packages.rag import feedback

client = TestClient(app)


@pytest.fixture
def fb_path(tmp_path, monkeypatch):
    """把反馈文件指到临时目录。"""
    p = tmp_path / "feedback.jsonl"
    monkeypatch.setattr(feedback, "FEEDBACK_PATH", p)
    return p


def test_post_feedback_up(fb_path):
    resp = client.post(
        "/feedback",
        json={"question": "什么是快速排序？", "answer": "快速排序是分治排序算法[1]。", "vote": "up", "scene": "concept"},
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    assert data["id"] == 1
    assert data["vote"] == "up"
    assert data["vote_cn"] == "有帮助"
    lines = fb_path.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 1
    assert json.loads(lines[0])["question"] == "什么是快速排序？"


def test_post_feedback_down_and_stats(fb_path):
    client.post("/feedback", json={"question": "q1", "answer": "a1", "vote": "up"})
    client.post("/feedback", json={"question": "q2", "answer": "a2", "vote": "down", "comment": "引用不对"})
    resp = client.get("/feedback")
    assert resp.status_code == 200
    body = resp.json()
    assert body["stats"] == {"total": 2, "up": 1, "down": 1}
    assert body["items"][0]["vote"] == "down"
    assert body["items"][0]["comment"] == "引用不对"


def test_post_feedback_invalid_vote(fb_path):
    resp = client.post("/feedback", json={"question": "q", "answer": "a", "vote": "maybe"})
    assert resp.status_code == 400


def test_post_feedback_blank_question(fb_path):
    resp = client.post("/feedback", json={"question": "   ", "answer": "a", "vote": "up"})
    assert resp.status_code == 400


def test_feedback_missing_file_returns_empty(tmp_path, monkeypatch):
    monkeypatch.setattr(feedback, "FEEDBACK_PATH", tmp_path / "not_exist.jsonl")
    resp = client.get("/feedback")
    assert resp.status_code == 200
    assert resp.json() == {"stats": {"total": 0, "up": 0, "down": 0}, "items": []}