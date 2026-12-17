"""知识库管理：文档清单与统计、按文档删除分块、重建 BM25 索引。

向量数据在 PostgreSQL 的 chunks 表里，删除或回灌后调用 bm25.rebuild() 刷新内存索引。
"""
from sqlalchemy import delete, func, select

from packages.common.database import SessionLocal
from packages.rag.bm25 import get_bm25
from packages.rag.models import Chunk


def list_documents() -> list[dict]:
    """按 source_file 聚合的文档清单：课程、文本块数、哈希前 12 位、路径、版本。"""
    with SessionLocal() as db:
        sf = Chunk.meta["source_file"].astext.label("source_file")
        course = Chunk.meta["course"].astext.label("course")
        path = Chunk.meta["path"].astext.label("path")
        digest = Chunk.meta["hash"].astext.label("hash")
        ver = Chunk.meta["doc_version"].astext.label("doc_version")
        rows = db.execute(
            select(sf, course, path, digest, ver, func.count().label("chunks"))
            .group_by(sf, course, path, digest, ver)
            .order_by(course, sf)
        ).all()
    return [
        {
            "source_file": r.source_file or "",
            "course": r.course or "",
            "path": r.path or "",
            "hash": (r.hash or "")[:12],
            "doc_version": r.doc_version or "",
            "chunks": int(r.chunks),
        }
        for r in rows
    ]


def kb_stats() -> dict:
    """知识库概览：文档数（按 source_file 去重）、文本块数、课程列表。"""
    with SessionLocal() as db:
        chunks = db.scalar(select(func.count()).select_from(Chunk)) or 0
        docs = db.scalar(select(func.count(func.distinct(Chunk.meta["source_file"].astext)))) or 0
        courses = db.scalars(
            select(Chunk.meta["course"].astext).distinct().order_by(Chunk.meta["course"].astext)
        ).all()
    return {"documents": int(docs), "chunks": int(chunks), "courses": [c for c in courses if c]}


def delete_document(source_file: str) -> dict:
    """按来源文件名删除该文档的全部文本块，并重建 BM25 索引。"""
    source_file = (source_file or "").strip()
    if not source_file:
        raise ValueError("source_file 不能为空")
    with SessionLocal() as db:
        res = db.execute(delete(Chunk).where(Chunk.meta["source_file"].astext == source_file))
        db.commit()
    deleted = int(res.rowcount or 0)
    if deleted == 0:
        raise ValueError(f"未找到来源文件：{source_file}")
    bm25 = get_bm25()
    bm25.rebuild()
    return {"source_file": source_file, "chunks_deleted": deleted, "bm25_chunks": bm25.size}


def rebuild_index() -> dict:
    """重建内存中的 BM25 索引（入库、回灌、删除之后调用）。"""
    bm25 = get_bm25()
    bm25.rebuild()
    return {"bm25_chunks": bm25.size}