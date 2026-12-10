"""文档解析：把 PDF / Word / Markdown / 纯文本转成纯文本。

- PDF/Word/Markdown 走 unstructured 自动分区，尽量保留表格与代码块。
- 纯文本 / 代码文件直接按文本读取（代码仓库基础文档与注释导入用）。
- 解析失败抛出清晰错误，由 ingest 层记录并跳过，不中断整批入库。
"""
from pathlib import Path

SUPPORTED_SUFFIXES = {".pdf", ".docx", ".md", ".txt", ".py", ".rst"}


def parse_file(path: str | Path) -> str:
    """按扩展名解析单个文件，返回纯文本。"""
    path = Path(path)
    suffix = path.suffix.lower()

    if suffix in {".md", ".txt", ".py", ".rst"}:
        return path.read_text(encoding="utf-8", errors="ignore")

    if suffix in {".pdf", ".docx"}:
        from unstructured.partition.auto import partition

        elements = partition(filename=str(path))
        return "\n".join(str(el) for el in elements if str(el).strip())

    raise ValueError(f"暂不支持的格式：{suffix}")
