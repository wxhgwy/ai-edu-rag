"""解析器格式覆盖测试：DOCX / PPTX / IPYNB 与按页输出。"""
import json
from pathlib import Path

from docx import Document
from pptx import Presentation
from pptx.util import Inches

from packages.rag.parser import SUPPORTED_SUFFIXES, parse_file, parse_file_pages


def test_supported_suffixes_cover_task_book():
    for suffix in (".pdf", ".docx", ".pptx", ".md", ".txt", ".py", ".rst", ".ipynb"):
        assert suffix in SUPPORTED_SUFFIXES


def test_parse_docx_pages(tmp_path):
    p = tmp_path / "课程讲义.docx"
    doc = Document()
    doc.add_heading("二叉树", level=1)
    doc.add_paragraph("二叉树每个结点最多有两个子结点。")
    table = doc.add_table(rows=1, cols=2)
    table.rows[0].cells[0].text = "遍历"
    table.rows[0].cells[1].text = "前序、中序、后序"
    doc.save(str(p))
    pages = parse_file_pages(p)
    assert pages and pages[0][0] == 1
    text = parse_file(p)
    assert "二叉树" in text and "前序" in text


def test_parse_pptx_pages(tmp_path):
    p = tmp_path / "网络课件.pptx"
    prs = Presentation()
    for title, body in (("应用层", "HTTP 使用 TCP 80 端口。"), ("传输层", "TCP 三次握手建立连接。")):
        slide = prs.slides.add_slide(prs.slide_layouts[5])
        slide.shapes.title.text = title
        box = slide.shapes.add_textbox(Inches(1), Inches(2), Inches(6), Inches(1))
        box.text_frame.text = body
    prs.save(str(p))
    pages = parse_file_pages(p)
    assert [no for no, _ in pages] == [1, 2]
    assert "HTTP" in pages[0][1] and "三次握手" in pages[1][1]


def test_parse_ipynb(tmp_path):
    p = tmp_path / "demo.ipynb"
    nb = {
        "cells": [
            {"cell_type": "markdown", "source": ["# 快速排序\n", "分治算法"]},
            {"cell_type": "code", "source": ["def quick_sort(a):\n", "    return a\n"], "outputs": []},
        ],
        "metadata": {},
        "nbformat": 4,
        "nbformat_minor": 5,
    }
    p.write_text(json.dumps(nb, ensure_ascii=False), encoding="utf-8")
    pages = parse_file_pages(p)
    assert pages[0][0] == 1
    text = parse_file(p)
    assert "快速排序" in text and "def quick_sort" in text


def test_parse_unsupported_still_raises(tmp_path):
    p = tmp_path / "x.xyz"
    p.write_text("x", encoding="utf-8")
    try:
        parse_file(p)
        assert False, "应抛出 ValueError"
    except ValueError:
        pass
