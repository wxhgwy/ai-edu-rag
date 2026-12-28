"""工单接口集成测试：走真实 PostgreSQL 完成创建、查询、作答全流程。

运行要求：数据库已启动、.env 已配置（本机已满足）。
测试产生的工单会在结束后清理，不污染队列。
"""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete

from app.main import app
from packages.common.database import SessionLocal
from packages.rag.models import Ticket

pytestmark = pytest.mark.db

client = TestClient(app)


@pytest.fixture
def created_ticket():
    """创建一条测试工单，测试结束后删除。"""
    resp = client.post("/tickets", json={"question": "什么是快速排序？", "scene": "concept"})
    assert resp.status_code == 201, resp.text
    ticket_id = resp.json()["id"]
    yield ticket_id, resp.json()
    # 清理：删除测试工单
    with SessionLocal() as db:
        db.execute(delete(Ticket).where(Ticket.id == ticket_id))
        db.commit()


def test_create_ticket(created_ticket):
    _, data = created_ticket
    assert data["status"] == "pending"
    assert data["question"] == "什么是快速排序？"
    assert data["scene"] == "concept"


def test_list_tickets_contains_created(created_ticket):
    ticket_id, _ = created_ticket
    resp = client.get("/tickets")
    assert resp.status_code == 200
    ids = [t["id"] for t in resp.json()]
    assert ticket_id in ids


def test_answer_ticket(created_ticket):
    ticket_id, _ = created_ticket
    resp = client.post(f"/tickets/{ticket_id}/answer", json={"answer": "快排是分治排序算法。"})
    assert resp.status_code == 200
    assert resp.json()["status"] == "answered"
    assert resp.json()["answer"] == "快排是分治排序算法。"


def test_answer_missing_ticket_404():
    resp = client.post("/tickets/99999999/answer", json={"answer": "x"})
    assert resp.status_code == 404


def test_filter_by_status(created_ticket):
    ticket_id, _ = created_ticket
    resp = client.get("/tickets", params={"status": "pending"})
    assert resp.status_code == 200
    ids = [t["id"] for t in resp.json()]
    assert ticket_id in ids
    # 过滤 answered 不应包含这条 pending 工单
    resp_answered = client.get("/tickets", params={"status": "answered"})
    ids_answered = [t["id"] for t in resp_answered.json()]
    assert ticket_id not in ids_answered
