"""引用原文定位测试：文本块定位与 /kb/source 跳转页。"""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.main import app
from packages.common.database import SessionLocal
from packages.rag.models import Chunk
from packages.rag.source_viewer import locate_span

pytestmark = pytest.mark.db

client = TestClient(app)


def _first_md_chunk_id() -> int:
    with SessionLocal() as db:
        cid = db.scalar(select(Chunk.id).where(Chunk.meta["path"].astext.like("%.md")).order_by(Chunk.id).limit(1))
    assert cid is not None
    return int(cid)


def test_locate_span_ignores_whitespace():
    source = "# 标题\n\n第一句。\n第二句。\n尾巴"
    span = locate_span(source, "第一句。第二句。")
    assert span == (source.index("第一句"), source.index("第二句") + len("第二句。"))


def test_locate_span_not_found():
    assert locate_span("abc", "xyz") is None


def test_source_view_highlights_chunk():
    cid = _first_md_chunk_id()
    resp = client.get("/kb/source", params={"chunk_id": cid})
    assert resp.status_code == 200, resp.text
    assert "text/html" in resp.headers["content-type"]
    text = resp.text
    assert "引用原文定位" in text
    assert '<mark id="hit">' in text
    assert "未找到完全对应的片段" not in text


def test_source_view_missing_chunk_404():
    resp = client.get("/kb/source", params={"chunk_id": -1})
    assert resp.status_code == 404
