"""考试时段开关测试：持久化存储、护栏生效、/guard/exam 接口。"""
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.main import app
from packages.rag import exam_store
from packages.rag.guard import is_exam_time, set_exam_windows

client = TestClient(app)


@pytest.fixture
def exam_file(tmp_path, monkeypatch):
    path = tmp_path / "exam_windows.json"
    monkeypatch.setenv("EXAM_CONFIG_PATH", str(path))
    set_exam_windows([])
    yield path
    set_exam_windows([])


def test_default_open(exam_file):
    body = client.get("/guard/exam").json()
    assert body["active"] is False
    assert body["windows"] == []


def test_put_exam_window_persists_and_closes(exam_file):
    now = datetime.now()
    payload = {"windows": [{"start": (now - timedelta(minutes=5)).isoformat(), "end": (now + timedelta(minutes=30)).isoformat()}]}
    resp = client.put("/guard/exam", json=payload)
    assert resp.status_code == 200, resp.text
    assert resp.json()["active"] is True
    assert exam_file.exists()
    # 即使不依赖进程内变量，从持久化文件读取也能判定考试中
    set_exam_windows([])
    assert is_exam_time(now) is True
    assert client.get("/guard/exam").json()["active"] is True

    cleared = client.post("/guard/exam/clear")
    assert cleared.status_code == 200
    assert cleared.json()["active"] is False
    assert is_exam_time(now) is False


def test_put_invalid_window_400(exam_file):
    now = datetime.now()
    resp = client.put("/guard/exam", json={"windows": [{"start": now.isoformat(), "end": (now - timedelta(hours=1)).isoformat()}]})
    assert resp.status_code == 400


def test_exam_store_ignores_bad_entries(exam_file):
    exam_file.write_text('{"windows": [{"start": "bad", "end": "bad"}]}', encoding="utf-8")
    assert exam_store.load_windows() == []
    assert exam_store.active_now() is False
