"""中文语义切分：把长文本切成 300-500 字、带 80 字重叠的 chunk。

- 先按句末标点与换行切句，再逐句累积，保证不把句子拦腰截断。
- 元数据由调用方传入（来源文件 / 页码 / 课程 / 知识点 / 版本），本模块只负责正文切分。
"""
import re

CHUNK_SIZE = 400
OVERLAP = 80

_SENT_SPLIT = re.compile(r"(?<=[。！？!?；;\n])")


def to_sentences(text: str) -> list[str]:
    """按句末标点 / 换行切成句子，去空白。"""
    parts = _SENT_SPLIT.split(text)
    return [p.strip() for p in parts if p.strip()]


def split_text(text: str, chunk_size: int = CHUNK_SIZE, overlap: int = OVERLAP) -> list[str]:
    """把文本切成指定大小的 chunk，相邻 chunk 之间保留 overlap 字重叠。"""
    if overlap >= chunk_size:
        raise ValueError("overlap 必须小于 chunk_size")

    sentences = to_sentences(text)
    chunks: list[str] = []
    buffer = ""

    for sent in sentences:
        if len(buffer) + len(sent) <= chunk_size:
            buffer += sent
            continue

        # 当前句加上会超长：先把 buffer 落盘，再带着 overlap 尾巴开新段
        if buffer:
            chunks.append(buffer.strip())
        tail = buffer[-overlap:] if len(buffer) > overlap else buffer
        buffer = tail + sent

        # 单句超长时硬切
        while len(buffer) > chunk_size:
            chunks.append(buffer[:chunk_size].strip())
            buffer = buffer[chunk_size - overlap :]

    if buffer.strip():
        chunks.append(buffer.strip())

    return [c for c in chunks if c]
