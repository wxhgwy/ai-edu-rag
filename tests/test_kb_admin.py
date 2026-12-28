"""知识库管理接口测试：走真实 PostgreSQL 上的知识库。

- 统计与文档清单：只读断言，不改数据。
- 删除文档：插入一条临时 chunk 再删，测试结束后清理，不影响真实语料。
"""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete

from app.main import app
from packages.common.database import SessionLocal
from packages.rag.models import Chunk

pytestmark = pytest.mark.db

client = TestClient(app)
TEMP_SOURCE = "__test_kb_doc__"


@pytest.fixture
def temp_chunk():
    """插入一条临时文档的分块，测试结束后删除。"""
    with SessionLocal() as db:
        db.add(Chunk(content="临时测试文档的内容。", meta={"source_file": TEMP_SOURCE, "course": "测试课程", "path": "__test__", "hash": "abc123"}))
        db.commit()
    yield TEMP_SOURCE
    with SessionLocal() as db:
        db.execute(delete(Chunk).where(Chunk.meta["source_file"].astext == TEMP_SOURCE))
        db.commit()


def test_kb_stats():
    resp = client.get("/kb/stats")
    assert resp.status_code == 200
    body = resp.json()
    assert body["chunks"] >= 1700
    assert body["documents"] >= 300
    assert len(body["courses"]) >= 4


def test_kb_documents():
    resp = client.get("/kb/documents")
    assert resp.status_code == 200
    docs = resp.json()
    assert isinstance(docs, list) and len(docs) >= 300
    sample = docs[0]
    for key in ("source_file", "course", "path", "hash", "doc_version", "chunks"):
        assert key in sample
    assert sum(d["chunks"] for d in docs) >= 1700


def test_kb_reindex():
    resp = client.post("/kb/reindex")
    assert resp.status_code == 200
    assert resp.json()["bm25_chunks"] >= 1700


def test_kb_delete_document(temp_chunk):
    # 临时分块应出现在清单中
    docs = client.get("/kb/documents").json()
    assert any(d["source_file"] == TEMP_SOURCE and d["course"] == "测试课程" for d in docs)

    resp = client.delete("/kb/documents", params={"source_file": TEMP_SOURCE})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["source_file"] == TEMP_SOURCE
    assert body["chunks_deleted"] >= 1
    assert body["bm25_chunks"] >= 1700

    docs_after = client.get("/kb/documents").json()
    assert not any(d["source_file"] == TEMP_SOURCE for d in docs_after)


def test_kb_delete_missing_document_404():
    resp = client.delete("/kb/documents", params={"source_file": "__no_such_doc__"})
    assert resp.status_code == 404


def test_kb_delete_blank_400():
    resp = client.delete("/kb/documents", params={"source_file": "   "})
    assert resp.status_code == 400
