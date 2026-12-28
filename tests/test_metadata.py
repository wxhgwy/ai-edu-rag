"""元数据补充测试：知识点代码映射、页码与 kp_code 回填结果。"""
import pytest
from sqlalchemy import text

from packages.common.database import SessionLocal
from packages.rag.kg_meta import concepts_for_chunk


def test_concepts_for_chunk_by_source_file():
    assert "dsa.array" in concepts_for_chunk("array_and_linkedlist__array.md")
    assert "dsa.hashing" in concepts_for_chunk("hashing__hash_collision.md")


def test_concepts_for_chunk_fallback_by_content():
    codes = concepts_for_chunk("unknown_source.md", "快速排序和归并排序都是分治算法。")
    assert isinstance(codes, list) and len(codes) <= 2


@pytest.mark.db
def test_db_chunks_have_page_and_kp_code():
    with SessionLocal() as db:
        total = db.execute(text("select count(*) from chunks")).scalar()
        missing_page = db.execute(text("select count(*) from chunks where not (meta ? 'page')")).scalar()
        missing_kp = db.execute(text("select count(*) from chunks where not (meta ? 'kp_code')")).scalar()
        nonempty = db.execute(
            text("select count(*) from chunks where jsonb_array_length(meta->'kp_code') > 0")
        ).scalar()
    assert total >= 1700
    assert missing_page == 0
    assert missing_kp == 0
    assert nonempty >= int(total * 0.9)
