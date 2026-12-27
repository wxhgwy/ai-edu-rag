"""增量回填文本块元数据：page（页码/幻灯片页）与 kp_code（知识点代码）。

- 已有 page 保留；缺失的统一记为 1（当前语料全部为 Markdown 单页文档）。
- kp_code 由 resources/kg/kg.json 的文件规则与概念别名映射得到，幂等可重跑。
- 不重新计算向量，不改变检索结果；可在入库后任意时刻运行。

用法（项目根目录）：
    venv\\Scripts\\python scripts\\backfill_meta.py
"""
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from sqlalchemy import select  # noqa: E402

from packages.common.database import SessionLocal  # noqa: E402
from packages.rag.kg_meta import concepts_for_chunk  # noqa: E402
from packages.rag.models import Chunk  # noqa: E402


def backfill(batch_size: int = 200) -> dict:
    total = with_page = with_kp = 0
    with SessionLocal() as db:
        rows = db.execute(select(Chunk.id, Chunk.content, Chunk.meta).order_by(Chunk.id)).all()
        for i, row in enumerate(rows):
            total += 1
            meta = dict(row.meta or {})
            page = meta.get("page")
            if page is None:
                meta["page"] = 1
                with_page += 1
            kp = concepts_for_chunk(meta.get("source_file", ""), row.content or "")
            if kp:
                with_kp += 1
            meta["kp_code"] = kp
            if meta != row.meta:
                chunk = db.get(Chunk, row.id)
                chunk.meta = meta
            if (i + 1) % batch_size == 0:
                db.commit()
        db.commit()
    return {"total": total, "page_filled": with_page, "kp_nonempty": with_kp}


if __name__ == "__main__":
    res = backfill()
    print(f"BACKFILL_META_OK：共 {res['total']} 个文本块，补 page {res['page_filled']} 个，"
          f"有知识点代码 {res['kp_nonempty']} 个")
