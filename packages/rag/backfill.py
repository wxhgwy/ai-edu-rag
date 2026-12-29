"""导师作答回灌：把工单的问答对写入知识库，供后续同类问题检索。"""
from packages.common.database import SessionLocal
from packages.rag.bm25 import get_bm25
from packages.rag.embed import get_embedder
from packages.rag.models import Chunk, Ticket


def backfill_ticket(ticket_id: int) -> dict:
    """把已作答工单的 Q&A 作为一条新 chunk 入库，工单置 closed。

    回灌后刷新 BM25 索引，使新内容立即可被稀疏检索命中。
    """
    with SessionLocal() as db:
        ticket = db.get(Ticket, ticket_id)
        if ticket is None:
            raise ValueError("工单不存在")
        if not ticket.answer:
            raise ValueError("工单尚未作答，无法回灌")
        text = f"问：{ticket.question}\n答：{ticket.answer}"
        meta_source = f"导师答疑-工单{ticket_id}"
        path = f"ticket://{ticket_id}"
        # 与普通语料保持同一套元数据字段：回灌问答记为第 1 页，知识点代码为空列表
        meta = {
            "source_file": meta_source,
            "course": "导师答疑",
            "path": path,
            "page": 1,
            "kp_code": [],
        }

    vec = get_embedder().encode([text])[0]

    with SessionLocal() as db:
        db.add(Chunk(content=text, meta=meta, embedding=vec))
        db.get(Ticket, ticket_id).status = "closed"
        db.commit()

    get_bm25().rebuild()
    return {"ticket_id": ticket_id, "chunks_added": 1}
