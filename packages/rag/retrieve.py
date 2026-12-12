"""纯向量检索：question → bge-m3 向量 → pgvector 余弦 Top-K。"""
from sqlalchemy import select

from packages.common.database import SessionLocal
from packages.rag.embed import get_embedder
from packages.rag.models import Chunk


def search(
    query: str,
    top_k: int = 5,
    files: list[str] | None = None,
    course: str | None = None,
) -> list[dict]:
    """纯向量余弦检索，返回 [{id, content, meta, score}]，score 为相似度。

    files 非空时只在指定来源文件内检索（供知识图谱按概念约束召回）；
    course 非空时只在指定课程内检索（防跨课程同名词误召回，如 Python 的「列表」与 DSA 的「列表」）。
    """
    qvec = get_embedder().encode([query])[0]
    dist = Chunk.embedding.cosine_distance(qvec)
    score = 1 - dist

    stmt = (
        select(Chunk, score.label("score"))
        .where(Chunk.embedding.isnot(None))
        .order_by(dist)
        .limit(top_k)
    )
    if files:
        stmt = stmt.where(Chunk.meta["source_file"].astext.in_(files))
    if course:
        stmt = stmt.where(Chunk.meta["course"].astext == course)

    with SessionLocal() as db:
        rows = db.execute(stmt).all()

    return [
        {"id": c.id, "content": c.content, "meta": c.meta, "score": float(s)}
        for c, s in rows
    ]


if __name__ == "__main__":
    import sys

    q = sys.argv[1] if len(sys.argv) > 1 else "什么是快速排序"
    top = int(sys.argv[2]) if len(sys.argv) > 2 else 3
    for r in search(q, top):
        print(f"[{r['score']:.4f}] {r['meta'].get('source_file')} | {r['content'][:60]}")
