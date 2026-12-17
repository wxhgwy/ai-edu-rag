"""BM25 稀疏检索：jieba 分词 + rank_bm25，返回 Top-K。

- 索引全量 chunk 文本，缓存在内存；入库后调用 rebuild() 重建。
- 与向量检索并列，作为混合检索的稀疏路。
"""
from functools import lru_cache

import jieba
from rank_bm25 import BM25Okapi
from sqlalchemy import select

from packages.common.database import SessionLocal
from packages.rag.models import Chunk


class Bm25Retriever:
    def __init__(self) -> None:
        self._ids: list[int] = []
        self._texts: list[str] = []
        self._metas: list[dict] = []
        self._bm25: BM25Okapi | None = None
        self.rebuild()

    def rebuild(self) -> None:
        """从数据库全量重载 chunk 并重建 BM25 索引。"""
        with SessionLocal() as db:
            rows = db.execute(select(Chunk.id, Chunk.content, Chunk.meta).order_by(Chunk.id)).all()
        self._ids = [r[0] for r in rows]
        self._texts = [r[1] for r in rows]
        self._metas = [r[2] for r in rows]
        corpus = [list(jieba.cut(t)) for t in self._texts]
        self._bm25 = BM25Okapi(corpus) if corpus else None

    @property
    def size(self) -> int:
        """当前索引中的文本块数量。"""
        return len(self._ids)

    def search(
        self,
        query: str,
        top_k: int = 20,
        files: set[str] | None = None,
        course: str | None = None,
    ) -> list[dict]:
        """返回 [{id, content, meta, score}]，score 为 BM25 得分（越大越相关）。

        files 非空时只在指定来源文件内排序（供知识图谱按概念约束召回）；
        course 非空时只在指定课程内排序。
        """
        if self._bm25 is None:
            return []
        tokens = list(jieba.cut(query))
        scores = self._bm25.get_scores(tokens)
        order = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)
        results: list[dict] = []
        for i in order:
            if files is not None and self._metas[i].get("source_file") not in files:
                continue
            if course and self._metas[i].get("course") != course:
                continue
            results.append(
                {
                    "id": self._ids[i],
                    "content": self._texts[i],
                    "meta": self._metas[i],
                    "score": float(scores[i]),
                }
            )
            if len(results) >= top_k:
                break
        return results


@lru_cache
def get_bm25() -> Bm25Retriever:
    """BM25 检索器单例。入库后需调用其 rebuild()。"""
    return Bm25Retriever()
