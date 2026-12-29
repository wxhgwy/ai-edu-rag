"""引用原文定位：按 chunk_id 读取原始文档，并在页面中高亮该引用对应的文本块。

- 语料全部为 Markdown，没有页码；引用定位到来源文件中的文本块位置。
- 文本块由切分器拼接句子而来，与原文在换行/空白处可能不同，因此匹配时忽略空白并建立回原下标的映射。
- 只允许读取 data/raw 目录下的原始文件；导师答疑回灌的 ticket:// 记录直接展示其问答原文。
"""
from __future__ import annotations

import html
from pathlib import Path

from packages.common.database import SessionLocal
from packages.rag.models import Chunk

RAW_DIR = Path(__file__).resolve().parent.parent.parent / "data" / "raw"
# 只有纯文本类来源才做原文高亮；PDF/Office 等二进制文件读出来是乱码，只展示入库文本块
TEXT_SUFFIXES = {".md", ".markdown", ".txt", ".py", ".rst", ".ipynb"}


def is_plain_text_suffix(suffix: str) -> bool:
    """后缀是否属于可直接读取并高亮原文的纯文本类型。"""
    return suffix.lower() in TEXT_SUFFIXES


def _compact_with_map(text: str) -> tuple[str, list[int]]:
    """去掉空白字符，并记录压缩串每个字符在原文中的下标。"""
    chars: list[str] = []
    positions: list[int] = []
    for i, ch in enumerate(text):
        if not ch.isspace():
            chars.append(ch)
            positions.append(i)
    return "".join(chars), positions


def locate_span(source_text: str, chunk_text: str) -> tuple[int, int] | None:
    """在原始文档中定位文本块，返回 [start, end) 下标；找不到返回 None。"""
    if not source_text or not chunk_text:
        return None
    idx = source_text.find(chunk_text)
    if idx >= 0:
        return idx, idx + len(chunk_text)

    compact_source, positions = _compact_with_map(source_text)
    compact_chunk, _ = _compact_with_map(chunk_text)
    if not compact_chunk:
        return None
    pos = compact_source.find(compact_chunk)
    if pos < 0:
        return None
    start = positions[pos]
    end = positions[pos + len(compact_chunk) - 1] + 1
    return start, end


def _render_html(title: str, meta: str, source_text: str, chunk_text: str, note: str = "") -> str:
    span = locate_span(source_text, chunk_text)
    if span:
        start, end = span
        before = html.escape(source_text[:start])
        hit = html.escape(source_text[start:end])
        after = html.escape(source_text[end:])
        body = f'<pre class="source">{before}<mark id="hit">{hit}</mark>{after}</pre>'
    else:
        safe_chunk = html.escape(chunk_text)
        body = (
            '<p class="warn">原始文件中未找到完全对应的片段，下面直接展示该引用文本块。</p>'
            f'<pre class="source"><mark id="hit">{safe_chunk}</mark></pre>'
        )
    note_html = f'<p class="note">{html.escape(note)}</p>' if note else ""
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>引用原文定位 - {html.escape(title)}</title>
<style>
  body {{ font-family: -apple-system, "Segoe UI", "Microsoft YaHei", sans-serif; margin: 0; background: #f6f7f9; color: #222; }}
  header {{ position: sticky; top: 0; background: #fff; border-bottom: 1px solid #ddd; padding: 14px 22px; z-index: 2; }}
  h1 {{ font-size: 18px; margin: 0 0 6px; }}
  .meta {{ color: #555; font-size: 13px; }}
  .note {{ background: #fff8e1; border-left: 4px solid #f0ad4e; padding: 8px 12px; margin: 14px 22px 0; font-size: 13px; }}
  .warn {{ margin: 14px 22px 0; color: #8a5300; font-size: 14px; }}
  .source {{ margin: 16px 22px 40px; padding: 18px 20px; background: #fff; border: 1px solid #ddd; border-radius: 8px; white-space: pre-wrap; word-break: break-word; line-height: 1.7; font-family: "Microsoft YaHei", "Consolas", monospace; font-size: 14px; }}
  mark#hit {{ background: #ffe066; padding: 2px 0; box-shadow: 0 0 0 2px #ffe066; }}
</style>
</head>
<body>
<header>
  <h1>引用原文定位：{html.escape(title)}</h1>
  <div class="meta">{html.escape(meta)}</div>
</header>
{note_html}
{body}
</body>
</html>"""


def render_source_view(chunk_id: int, raw_dir: Path | None = None) -> str:
    """根据 chunk_id 返回带高亮的原文 HTML；文本块不存在时抛 ValueError。"""
    with SessionLocal() as db:
        chunk = db.get(Chunk, int(chunk_id))
        if chunk is None:
            raise ValueError("文本块不存在")
        content = chunk.content or ""
        meta = chunk.meta or {}

    source_file = meta.get("source_file", "") or "未命名来源"
    course = meta.get("course", "") or "未分类"
    path_str = meta.get("path", "") or ""
    page = meta.get("page")
    kp = meta.get("kp_code") or []
    header_meta = (
        f"课程：{course} ｜ 来源文件：{source_file} ｜ 页码：{page if page is not None else '—'} ｜ "
        f"知识点：{', '.join(kp) if kp else '—'} ｜ 文本块 #{chunk_id}"
    )
    base_note = "语料为 Markdown 文档，无固定页码；高亮处为该引用对应的原文文本块。"

    if path_str.startswith("ticket://"):
        return _render_html(source_file, header_meta, content, content, note="该引用来自导师答疑回灌，展示回灌的问答原文。")

    raw_root = (raw_dir or RAW_DIR).resolve()
    try:
        path = Path(path_str).resolve()
    except OSError:
        path = None
    if path is None or not path.is_file() or raw_root not in path.parents:
        return _render_html(source_file, header_meta, content, content, note="原始文件不可用或不在语料目录中，下面展示入库的文本块内容。")

    if not is_plain_text_suffix(path.suffix):
        return _render_html(
            source_file,
            header_meta,
            content,
            content,
            note=f"原始文件为 {path.suffix or '未知'} 二进制格式，当前展示入库的文本块内容，不做原文高亮。",
        )

    try:
        source_text = path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return _render_html(source_file, header_meta, content, content, note="原始文件读取失败，下面展示入库的文本块内容。")
    return _render_html(source_file, header_meta, source_text, content, note=base_note)