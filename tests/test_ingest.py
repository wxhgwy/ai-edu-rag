"""入库流水线增量逻辑测试：路径规范化 + 幂等性。

回归背景：曾因绝对路径/相对路径混用，导致同一文档被重复入库（同名文档两条 path）。
本测试锁死"复用同一文件不得产生重复 chunk"这一行为。
"""
import pytest
from pathlib import Path

from sqlalchemy import delete, func, select, text

from packages.common.database import SessionLocal
from packages.rag.ingest import ingest_file
from packages.rag.models import Chunk

pytestmark = [pytest.mark.db, pytest.mark.model]

COURSE = "_pytest_dummy"
TMP_DIR = Path(__file__).resolve().parent.parent / "data" / "_pytest_dummy"


def _chunk_count(path: Path) -> int:
    with SessionLocal() as db:
        return (
            db.scalar(
                select(func.count())
                .select_from(Chunk)
                .where(Chunk.meta["path"].astext == str(path.resolve()))
            )
            or 0
        )


def _cleanup(path: Path) -> None:
    with SessionLocal() as db:
        db.execute(delete(Chunk).where(Chunk.meta["path"].astext == str(path.resolve())))
        db.commit()


def test_reingest_same_file_no_duplicate():
    """相对路径与绝对路径指向同一文件时，第二次入库必须跳过、不产生重复 chunk。"""
    TMP_DIR.mkdir(parents=True, exist_ok=True)
    f = TMP_DIR / "dummy.md"
    f.write_text("# 测试文档\n\n这是用于验证增量入库幂等性的段落内容。" * 8, encoding="utf-8")

    try:
        # 第一次：相对路径入库
        rel = f.relative_to(Path(__file__).resolve().parent.parent)
        n1, updated1 = ingest_file(rel, COURSE)
        assert updated1 is True
        count1 = _chunk_count(f)
        assert count1 == n1

        # 第二次：绝对路径指向同一文件，内容未变，必须跳过
        n2, updated2 = ingest_file(f, COURSE)
        assert updated2 is False
        assert n2 == 0
        assert _chunk_count(f) == count1, "未改动文件重复入库，产生重复 chunk"

        # 文件未变但向量模型版本变了，必须重算而不是跳过
        with SessionLocal() as db:
            db.execute(
                text(
                    "update chunks set meta = jsonb_set(meta, '{embed_model}', '\"old-model\"') "
                    "where meta->>'path' = :p"
                ),
                {"p": str(f.resolve())},
            )
            db.commit()
        n3, updated3 = ingest_file(f, COURSE)
        assert updated3 is True
        assert n3 == count1
        with SessionLocal() as db:
            models = db.execute(
                text("select distinct meta->>'embed_model' from chunks where meta->>'path' = :p"),
                {"p": str(f.resolve())},
            ).scalars().all()
        assert models != ["old-model"]
        assert _chunk_count(f) == count1
    finally:
        _cleanup(f)
        if f.exists():
            f.unlink()
        if TMP_DIR.exists() and not any(TMP_DIR.iterdir()):
            TMP_DIR.rmdir()


def test_changed_file_replaces_chunks():
    """文件内容改变后，旧 chunk 全部替换，总数以新切分为准。"""
    TMP_DIR.mkdir(parents=True, exist_ok=True)
    f = TMP_DIR / "changed.md"
    f.write_text("# 测试\n\n短内容。" * 5, encoding="utf-8")

    try:
        n1, _ = ingest_file(f, COURSE)
        assert _chunk_count(f) == n1

        f.write_text("# 测试\n\n" + "这是一段明显更长的内容，用来触发重新切分。" * 40, encoding="utf-8")
        n2, updated = ingest_file(f, COURSE)
        assert updated is True
        assert _chunk_count(f) == n2, "旧 chunk 未清理干净"
        assert n2 > n1
    finally:
        _cleanup(f)
        if f.exists():
            f.unlink()
        if TMP_DIR.exists() and not any(TMP_DIR.iterdir()):
            TMP_DIR.rmdir()
