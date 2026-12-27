"""把轻量课程知识图谱的概念代码映射到文本块元数据（chunks.meta.kp_code）。

- 优先按来源文件名与 kg.json 中概念的 files 规则匹配（exact: / prefix: / 精确文件名）。
- 来源文件未挂到图谱时，退化为按概念别名与文本内容匹配，最多取 2 个最长命中的概念。
- 仅依赖本地 kg.json 与规则，不调用大模型，结果确定可复现。
"""
from functools import lru_cache

from packages.rag.graph import get_kg


@lru_cache(maxsize=1)
def _file_rules() -> tuple[dict[str, list[str]], list[tuple[str, str]]]:
    """返回 (精确文件名 -> 概念列表, [(文件名前缀, 概念)])。"""
    exact: dict[str, list[str]] = {}
    prefixes: list[tuple[str, str]] = []
    kg = get_kg()
    for cid, node in kg.nodes.items():
        for pattern in node.get("files", []) or []:
            if pattern.startswith("prefix:"):
                prefixes.append((pattern[len("prefix:"):], cid))
            elif pattern.startswith("exact:"):
                exact.setdefault(pattern[len("exact:"):], []).append(cid)
            else:
                exact.setdefault(pattern, []).append(cid)
    return exact, prefixes


def concepts_for_chunk(source_file: str, content: str = "") -> list[str]:
    """给一个文本块返回知识点代码列表（可能为空）。"""
    exact, prefixes = _file_rules()
    codes: list[str] = list(exact.get(source_file, []))
    if not codes:
        for prefix, cid in prefixes:
            if source_file.startswith(prefix) and cid not in codes:
                codes.append(cid)
    if not codes and content:
        codes = get_kg().match(content)[:2]
    return codes
