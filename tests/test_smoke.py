"""冒烟测试：应用可导入、核心路由已注册。"""
from app.main import app


def test_app_imports() -> None:
    assert app.title == "AI_EDU RAG 知识库问答模块"


def test_core_routes_registered() -> None:
    paths = set(app.openapi()["paths"])
    assert "/health" in paths
    assert "/tickets" in paths
    assert "/ask" in paths
    assert "/kb/stats" in paths
    assert "/guard/exam" in paths
    assert "/practice/hello" not in paths


def test_mentor_admin_endpoints_require_token_when_configured(monkeypatch):
    """配置 MENTOR_TOKEN 后，管理接口无令牌或令牌错误应返回 401。"""
    from fastapi.testclient import TestClient

    from packages.common.config import get_settings
    from packages.rag import exam_store, guard_api

    monkeypatch.setenv("MENTOR_TOKEN", "test-mentor-token")
    get_settings.cache_clear()
    try:
        client = TestClient(app)
        assert client.post("/guard/exam/clear").status_code == 401
        assert client.put("/guard/exam", json={"windows": []}).status_code == 401
        assert client.post("/guard/exam/clear", headers={"X-Mentor-Token": "wrong"}).status_code == 401
        assert client.delete("/kb/documents", params={"source_file": "x.md"}).status_code == 401
        assert client.post("/kb/reindex").status_code == 401
        assert client.post("/tickets/1/backfill").status_code == 401

        monkeypatch.setattr(exam_store, "save_windows", lambda windows: [])
        monkeypatch.setattr(guard_api, "set_exam_windows", lambda windows: None)
        ok = client.post("/guard/exam/clear", headers={"X-Mentor-Token": "test-mentor-token"})
        assert ok.status_code == 200
    finally:
        get_settings.cache_clear()


def test_mentor_admin_endpoints_open_when_token_unset(monkeypatch):
    """默认留空 MENTOR_TOKEN 时为单机演示模式，管理接口不校验请求头。"""
    from fastapi.testclient import TestClient

    from packages.common.config import get_settings
    from packages.rag import exam_store, guard_api

    monkeypatch.setenv("MENTOR_TOKEN", "")
    get_settings.cache_clear()
    try:
        monkeypatch.setattr(exam_store, "save_windows", lambda windows: [])
        monkeypatch.setattr(guard_api, "set_exam_windows", lambda windows: None)
        client = TestClient(app)
        assert client.post("/guard/exam/clear").status_code == 200
    finally:
        get_settings.cache_clear()
