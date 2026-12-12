"""清理孤儿 chunk：语料文件被删除/改名后，库里对应记录要一起清掉。

用法：python scripts/prune_stale.py [--dry-run]
判定口径：chunk 的 (course, source_file) 必须在 data/raw/<course>/<source_file> 存在。
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from packages.common.database import SessionLocal
from packages.rag.models import Chunk
from sqlalchemy import delete, func, select

RAW = ROOT / "data" / "raw"


def existing_pairs() -> set[tuple[str, str]]:
    pairs: set[tuple[str, str]] = set()
    for course_dir in RAW.iterdir():
        if not course_dir.is_dir():
            continue
        for f in course_dir.iterdir():
            if f.is_file():
                pairs.add((course_dir.name, f.name))
    return pairs


def run(dry_run: bool = False) -> None:
    pairs = existing_pairs()
    with SessionLocal() as db:
        rows = db.execute(
            select(Chunk.meta["course"].astext, Chunk.meta["source_file"].astext, func.count())
            .group_by(Chunk.meta["course"].astext, Chunk.meta["source_file"].astext)
        ).all()

        stale = [(c, f) for c, f, _ in rows if (c, f) not in pairs or c is None or f is None]
        if not stale:
            print("没有孤儿 chunk，库与语料目录一致。")
            return

        total_chunks = db.scalar(select(func.count()).select_from(Chunk))
        for course, source in stale:
            n = db.scalar(
                select(func.count()).select_from(Chunk).where(
                    Chunk.meta["course"].astext == course,
                    Chunk.meta["source_file"].astext == source,
                )
            )
            print(f"  {'将删除' if dry_run else '删除'} {course} / {source} → {n} chunk")
        stale_count = db.scalar(
            select(func.count()).select_from(Chunk).where(
                (Chunk.meta["course"].astext + "||" + Chunk.meta["source_file"].astext).in_(
                    [f"{c}||{f}" for c, f in stale]
                )
            )
        )
        print(f"孤儿文件 {len(stale)} 个 / 待删 chunk {stale_count} 个（当前共 {total_chunks}）")
        if dry_run:
            return
        db.execute(
            delete(Chunk).where(
                (Chunk.meta["course"].astext + "||" + Chunk.meta["source_file"].astext).in_(
                    [f"{c}||{f}" for c, f in stale]
                )
            )
        )
        db.commit()
        print("清理后总数：", db.scalar(select(func.count()).select_from(Chunk)))


if __name__ == "__main__":
    run(dry_run="--dry-run" in sys.argv)
