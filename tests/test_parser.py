"""文档解析单元测试（纯文本 / Markdown，不依赖 unstructured 与模型）。"""
from packages.rag.parser import parse_file


def test_parse_markdown(tmp_path):
    p = tmp_path / "doc.md"
    p.write_text("# 标题\n正文内容第一段。\n\n正文第二段。", encoding="utf-8")
    text = parse_file(p)
    assert "标题" in text
    assert "正文内容第一段" in text


def test_parse_text(tmp_path):
    p = tmp_path / "doc.txt"
    p.write_text("纯文本内容", encoding="utf-8")
    assert parse_file(p) == "纯文本内容"


def test_parse_unsupported_raises(tmp_path):
    p = tmp_path / "doc.xyz"
    p.write_text("x", encoding="utf-8")
    try:
        parse_file(p)
        assert False, "应抛出异常"
    except ValueError:
        pass
