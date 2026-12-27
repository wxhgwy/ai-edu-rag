"""bge-reranker-base 交叉编码器重排。

- 单例加载本地重排模型，避免重复加载 1GB 权重。
- 模型路径优先读环境变量 BGE_RERANKER_PATH，默认指向 ModelScope 默认缓存目录。
- 输入 (query, doc) 对，输出相关性分数，分数越高越相关。
"""
import os
from functools import lru_cache
from pathlib import Path

DEFAULT_RERANKER_PATH = os.environ.get(
    "BGE_RERANKER_PATH",
    str(Path.home() / ".cache" / "modelscope" / "models" / "BAAI--bge-reranker-base" / "snapshots" / "master"),
)


class Reranker:
    def __init__(self, model_path: str = DEFAULT_RERANKER_PATH) -> None:
        from FlagEmbedding import FlagReranker

        self._reranker = FlagReranker(model_path, use_fp16=False)

    def score(self, query: str, docs: list[str]) -> list[float]:
        """对每个 doc 与 query 计算相关性分数，返回同长 list。"""
        if not docs:
            return []
        pairs = [[query, doc] for doc in docs]
        scores = self._reranker.compute_score(pairs, normalize=True)
        return [float(s) for s in scores]


@lru_cache
def get_reranker() -> Reranker:
    """重排器单例。"""
    return Reranker()
