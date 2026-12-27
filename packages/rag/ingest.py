"""入库流水线：解析 → 切分 → 向量化 → 写入 pgvector，支持增量更新。

- 增量：按文件路径 + SHA256 哈希比对，未变化跳过；变化则删除旧 chunk 重算。
- 换模型：chunk 记录 embed_model / embed_version，与当前模型不一致时即使文件未变也会重算。
- 可重复执行：脚本从空库到有数据、以及数据已存在时都能安全运行。
"""
import hashlib
from pathlib import Path

from sqlalchemy import delete, select

from packages.common.database import SessionLocal
from packages.rag.chunker import split_text
from packages.rag.embed import (
    EMBED_MODEL_NAME,
    EMBED_MODEL_VERSION,
    get_embedder,
)
from packages.rag.kg_meta import concepts_for_chunk
from packages.rag.models import Chunk
from packages.rag.parser import SUPPORTED_SUFFIXES, parse_file_pages

RAW_DIR = Path(__file__).resolve().parent.parent.parent / "data" / "raw"


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(65536), b""):
            h.update(block)
    return h.hexdigest()


def _existing_meta(db, path_str: str) -> dict | None:
    return db.scalar(
        select(Chunk.meta)
        .where(Chunk.meta["path"].astext == path_str)
        .order_by(Chunk.id.desc())
        .limit(1)
    )


def ingest_file(
    path: str | Path, course: str, force: bool = False, extra_meta: dict | None = None
) -> tuple[int, bool]:
    """入库单个文件，返回 (chunk 数, 是否更新)。未变化且向量模型未变时返回 (0, False)。"""
    path = Path(path).resolve()      # 统一绝对路径，避免相对/绝对混用导致重复入库
    path_str = str(path)
    digest = file_sha256(path)

    with SessionLocal() as db:
        old = _existing_meta(db, path_str) or {}
        same_content = old.get("hash") == digest
        same_model = (
            old.get("embed_model") == EMBED_MODEL_NAME
            and old.get("embed_version") == EMBED_MODEL_VERSION
        )
        if not force and same_content and same_model:
            return 0, False
        db.execute(delete(Chunk).where(Chunk.meta["path"].astext == path_str))
        db.commit()

    entries: list[tuple[int, str]] = []
    for page_no, page_text in parse_file_pages(path):
        for content in split_text(page_text):
            entries.append((page_no, content))
    if not entries:
        return 0, False

    vecs = get_embedder().encode([content for _, content in entries])

    with SessionLocal() as db:
        for (page_no, content), vec in zip(entries, vecs):
            meta = {
                "path": path_str,
                "source_file": path.name,
                "course": course,
                "page": page_no,
                "kp_code": concepts_for_chunk(path.name, content),
                "hash": digest,
                "embed_model": EMBED_MODEL_NAME,
                "embed_version": EMBED_MODEL_VERSION,
            }
            if extra_meta:
                meta.update(extra_meta)
            db.add(Chunk(content=content, meta=meta, embedding=vec))
        db.commit()

    return len(entries), True


def ingest_directory(
    directory: str | Path, course: str, extra_meta: dict | None = None, force: bool = False
) -> dict:
    """入库目录下全部支持的文件，返回 {文件名: (chunk 数, 是否更新)}。"""
    directory = Path(directory)
    result: dict[str, tuple[int, bool]] = {}
    for p in sorted(directory.iterdir()):
        if not p.is_file():
            continue
        if p.suffix.lower() not in SUPPORTED_SUFFIXES:
            continue
        try:
            result[p.name] = ingest_file(p, course, force=force, extra_meta=extra_meta)
        except Exception as exc:  # noqa: BLE001  单文件失败不中断整批
            result[p.name] = (f"ERROR: {exc}", False)
    return result


if __name__ == "__main__":
    import sys

    course = sys.argv[1] if len(sys.argv) > 1 else "未分类"
    target = Path(sys.argv[2]) if len(sys.argv) > 2 else RAW_DIR
    if not target.exists():
        print(f"目录不存在：{target}")
        sys.exit(1)
    for name, (n, updated) in ingest_directory(target, course).items():
        print(f"{'UPDATED' if updated else 'SKIP'}  {name}: {n}")
