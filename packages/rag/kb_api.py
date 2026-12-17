"""知识库管理接口：文档清单、统计、按文档删除、重建 BM25 索引。"""
from fastapi import APIRouter, HTTPException, Query

from packages.rag.kb_admin import delete_document, kb_stats, list_documents, rebuild_index

router = APIRouter(prefix="/kb", tags=["kb"])


@router.get("/stats")
def get_kb_stats():
    """知识库概览：文档数、文本块数、课程列表。"""
    return kb_stats()


@router.get("/documents")
def get_kb_documents():
    """按 source_file 聚合的文档清单。"""
    return list_documents()


@router.delete("/documents")
def delete_kb_document(source_file: str = Query(..., description="要删除的来源文件名（source_file）")):
    """删除一份文档的全部分块并重建 BM25 索引。"""
    try:
        return delete_document(source_file)
    except ValueError as exc:
        code = 404 if "未找到" in str(exc) else 400
        raise HTTPException(status_code=code, detail=str(exc)) from exc


@router.post("/reindex")
def reindex_kb():
    """重建内存中的 BM25 索引。"""
    return rebuild_index()