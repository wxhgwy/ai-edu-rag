"""问答核心纯函数测试：Prompt 拼接与引用解析。"""
from packages.rag.ask import build_prompt, parse_citations


def _chunks():
    return [
        {"id": 101, "content": "列表可变，元组不可变。", "meta": {"source_file": "a.md", "course": "Python"}},
        {"id": 102, "content": "快速排序是分治算法。", "meta": {"source_file": "b.md", "course": "算法"}},
    ]


def test_build_prompt_contains_numbered_refs():
    prompt = build_prompt("列表和元组的区别", _chunks(), "concept")
    assert "[1] 列表可变，元组不可变。" in prompt
    assert "[2] 快速排序是分治算法。" in prompt
    assert "列表和元组的区别" in prompt


def test_parse_citations_binds_and_dedups():
    raw = "第一句。[1] 第二句。[2] 再引一次 [1]。"
    text, citations = parse_citations(raw, _chunks())
    assert len(citations) == 2
    assert citations[0]["chunk_id"] == 101
    assert citations[1]["chunk_id"] == 102
    assert citations[0]["source_file"] == "a.md"


def test_parse_citations_ignores_out_of_range():
    raw = "只有 [1] 和越界的 [9]。"
    _, citations = parse_citations(raw, _chunks())
    assert len(citations) == 1
    assert citations[0]["chunk_id"] == 101
