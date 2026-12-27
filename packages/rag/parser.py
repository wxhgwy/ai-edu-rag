"""文档解析：把 PDF / Word / PPT / Markdown / Jupyter / 纯文本与代码文件转成按页（或幻灯片）组织的文本。

- PDF 用 pypdf 按页抽取（稳定、离线、无需下载模型）；Word 用 python-docx，PPT 用 python-pptx。
- PDF/Word/PPT 尽量保留表格与代码块文本；Jupyter 用标准库 json 抽取 Markdown 与代码单元。
- Markdown / 纯文本 / 代码文件直接按文本读取（代码仓库基础文档与注释导入用）。
- 解析失败抛出清晰错误，由 ingest 层记录并跳过，不中断整批入库。
"""
import json
from pathlib import Path

SUPPORTED_SUFFIXES = {
    ".pdf", ".docx", ".pptx", ".md", ".txt", ".py", ".rst", ".ipynb",
}


def _parse_ipynb(path: Path) -> list[tuple[int, str]]:
    """Jupyter 笔记本：抽取 Markdown 单元与代码单元源码，整体作为第 1 页文本。"""
    data = json.loads(path.read_text(encoding="utf-8", errors="ignore"))
    cells = data.get("cells", []) if isinstance(data, dict) else []
    parts: list[str] = []
    for idx, cell in enumerate(cells, start=1):
        src = cell.get("source", "")
        if isinstance(src, list):
            src = "".join(str(x) for x in src)
        src = str(src).strip()
        if not src:
            continue
        kind = cell.get("cell_type", "code")
        if kind == "markdown":
            parts.append(src)
        elif kind == "code":
            parts.append(f"# [notebook cell {idx}]\n{src}")
    return [(1, "\n\n".join(parts))] if parts else []


def _parse_pptx(path: Path) -> list[tuple[int, str]]:
    """PPTX：按幻灯片抽取文本框、表格与备注，页码记为幻灯片序号。"""
    from pptx import Presentation

    prs = Presentation(str(path))
    pages: list[tuple[int, str]] = []
    for slide_no, slide in enumerate(prs.slides, start=1):
        parts: list[str] = []
        for shape in slide.shapes:
            if getattr(shape, "has_text_frame", False) and shape.text_frame is not None:
                text = "\n".join(p.text for p in shape.text_frame.paragraphs).strip()
                if text:
                    parts.append(text)
            if getattr(shape, "has_table", False):
                for row in shape.table.rows:
                    cells = [cell.text.strip() for cell in row.cells]
                    if any(cells):
                        parts.append(" | ".join(cells))
        notes = ""
        try:
            if slide.has_notes_slide and slide.notes_slide.notes_text_frame is not None:
                notes = slide.notes_slide.notes_text_frame.text.strip()
        except Exception:  # noqa: BLE001 个别损坏备注不影响正文抽取
            notes = ""
        if notes:
            parts.append(f"[备注] {notes}")
        if parts:
            pages.append((slide_no, "\n".join(parts)))
    return pages


def _parse_docx(path: Path) -> list[tuple[int, str]]:
    """DOCX：用 python-docx 按文档顺序抽取段落与表格文本，整体作为第 1 页。"""
    from docx import Document
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    doc = Document(str(path))
    parts: list[str] = []
    for child in doc.element.body.iterchildren():
        tag = str(getattr(child, "tag", ""))
        if tag.endswith("}p"):
            text = Paragraph(child, doc).text.strip()
            if text:
                parts.append(text)
        elif tag.endswith("}tbl"):
            table = Table(child, doc)
            for row in table.rows:
                cells = [cell.text.strip() for cell in row.cells]
                if any(cells):
                    parts.append(" | ".join(cells))
    return [(1, "\n".join(parts))] if parts else []


def parse_file_pages(path: str | Path) -> list[tuple[int, str]]:
    """按来源格式解析文件，返回 [(页码, 文本)]；Markdown/文本/代码为 [(1, 正文)]。"""
    path = Path(path)
    suffix = path.suffix.lower()

    if suffix in {".md", ".txt", ".py", ".rst"}:
        return [(1, path.read_text(encoding="utf-8", errors="ignore"))]

    if suffix == ".ipynb":
        return _parse_ipynb(path)

    if suffix == ".pptx":
        return _parse_pptx(path)

    if suffix == ".docx":
        return _parse_docx(path)

    if suffix == ".pdf":
        from pypdf import PdfReader

        reader = PdfReader(str(path))
        pages: list[tuple[int, str]] = []
        for idx, page in enumerate(reader.pages, start=1):
            text = (page.extract_text() or "").strip()
            if text:
                pages.append((idx, text))
        return pages

    raise ValueError(f"暂不支持的格式：{suffix}")


def parse_file(path: str | Path) -> str:
    """按扩展名解析单个文件，返回纯文本（多页以空行拼接）。"""
    pages = parse_file_pages(path)
    return "\n\n".join(text for _, text in pages if text)
