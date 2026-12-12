"""落地性检查：标出回答中缺少知识库依据的句子。

做法：把回答按句切开，逐句与本次检索到的 chunk 计算 bge-m3 余弦相似度，
低于阈值即判为「低支撑」——这类句子通常是模型自己补充的背景知识，不是资料里的内容。
不调用大模型，纯向量比对，结果可复现、可解释。
"""
import re
from dataclasses import dataclass

import numpy as np

from packages.rag.embed import get_embedder

_SENT_SPLIT = re.compile(r"(?<=[。！？!?；;\n])")
_CITE_RE = re.compile(r"\[\d+\]")
# 「资料中没有……」本身就是诚实声明，不该被标成低支撑句
_DISCLAIMER_RE = re.compile(r"资料中(没有|未|不包含|找不到)")

DEFAULT_THRESHOLD = 0.65
# 阈值 0.65 是按样本实测定的：有依据的改写句 0.74~0.96，无关句 0.53~0.55，取中间空档
# 太短的句子（如「如下：」）没有判断意义，直接算作支撑，避免噪声
_MIN_LEN = 6


@dataclass
class SupportCheckResult:
    """单句支撑检查结果。"""

    sentence: str
    supported: bool
    score: float


def split_sentences(answer: str) -> list[str]:
    """按中文句末标点切句，去掉引用角标，过滤空白与过短片段。"""
    raw = _CITE_RE.sub("", answer)
    parts = [p.strip() for p in _SENT_SPLIT.split(raw)]
    return [p for p in parts if p and len(p) >= _MIN_LEN]


def check_support(
    answer: str, contexts: list[str], threshold: float = DEFAULT_THRESHOLD
) -> list[SupportCheckResult]:
    """逐句评估回答是否被 contexts 支撑；contexts 为空时全部判为不支撑。"""
    sentences = split_sentences(answer)
    if not sentences:
        return []
    if not contexts:
        return [SupportCheckResult(s, False, 0.0) for s in sentences]

    embedder = get_embedder()
    # 一次编码：句子在前，context 在后
    vectors = embedder.encode(sentences + contexts)
    sent_vecs = np.array(vectors[: len(sentences)], dtype="float32")
    ctx_vecs = np.array(vectors[len(sentences) :], dtype="float32")

    # 归一化后点积 = 余弦相似度
    sent_norm = sent_vecs / np.linalg.norm(sent_vecs, axis=1, keepdims=True).clip(min=1e-8)
    ctx_norm = ctx_vecs / np.linalg.norm(ctx_vecs, axis=1, keepdims=True).clip(min=1e-8)
    sim = sent_norm @ ctx_norm.T

    results: list[SupportCheckResult] = []
    for i, sentence in enumerate(sentences):
        if _DISCLAIMER_RE.search(sentence):
            results.append(SupportCheckResult(sentence, True, 1.0))
            continue
        score = float(sim[i].max())
        results.append(SupportCheckResult(sentence, score >= threshold, round(score, 4)))
    return results


def mark_low_support(
    answer: str, contexts: list[str], threshold: float = DEFAULT_THRESHOLD
) -> tuple[str, list[SupportCheckResult]]:
    """给低支撑句加标注，返回（标注后的回答, 逐句结果）。

    标注用全角方括号追加在句末，学生端可以直接看出来哪句不是资料里的原话。
    """
    results = check_support(answer, contexts, threshold)
    if not results:
        return answer, []
    pieces: list[str] = []
    for r in results:
        pieces.append(r.sentence + ("" if r.supported else "［低支撑］"))
    return "".join(pieces), results
