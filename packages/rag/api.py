"""工单路由：学生提交问题生成工单，导师端查看队列并作答。

- POST   /tickets             学生提交问题，生成待作答工单
- GET    /tickets             导师端查看工单队列（可 status 过滤）
- POST   /tickets/{id}/answer 导师作答，status 置 answered
"""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from packages.common.auth import require_mentor_token
from packages.common.database import get_db
from packages.rag.backfill import backfill_ticket
from packages.rag.models import Ticket
from packages.rag.schemas import TicketAnswer, TicketCreate, TicketOut

router = APIRouter(prefix="/tickets", tags=["tickets"])


@router.post("", response_model=TicketOut, status_code=201)
def create_ticket(payload: TicketCreate, db: Session = Depends(get_db)):
    """学生提交问题，生成一条待作答工单。"""
    ticket = Ticket(question=payload.question, scene=payload.scene, status="pending")
    db.add(ticket)
    db.commit()
    db.refresh(ticket)
    return ticket


@router.get("", response_model=list[TicketOut])
def list_tickets(
    status: str | None = Query(default=None, description="按状态过滤：pending/answered/closed"),
    db: Session = Depends(get_db),
):
    """工单队列：按创建时间倒序，可选 status 过滤。"""
    stmt = select(Ticket).order_by(Ticket.created_at.desc(), Ticket.id.desc())
    if status:
        stmt = stmt.where(Ticket.status == status)
    return list(db.scalars(stmt).all())


@router.post("/{ticket_id}/answer", response_model=TicketOut, dependencies=[Depends(require_mentor_token)])
def answer_ticket(ticket_id: int, payload: TicketAnswer, db: Session = Depends(get_db)):
    """导师作答：写入 answer，status 置 answered。"""
    ticket = db.get(Ticket, ticket_id)
    if ticket is None:
        raise HTTPException(status_code=404, detail="工单不存在")
    ticket.answer = payload.answer
    ticket.status = "answered"
    db.commit()
    db.refresh(ticket)
    return ticket


@router.post("/{ticket_id}/backfill", dependencies=[Depends(require_mentor_token)])
def backfill(ticket_id: int):
    """导师作答后一键回灌知识库：Q&A 写入 chunks，工单置 closed。"""
    try:
        return backfill_ticket(ticket_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
