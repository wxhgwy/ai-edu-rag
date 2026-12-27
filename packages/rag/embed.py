"""bge-m3 向量化封装。

- 单例加载本地 bge-m3，避免重复加载 2GB 权重。
- 模型路径优先读环境变量 BGE_M3_PATH，默认指向 ModelScope 默认缓存目录。
- 输出 1024 维稠密向量，供 pgvector 入库与检索。
"""
import os
from functools import lru_cache
from pathlib import Path

DEFAULT_MODEL_PATH = os.environ.get(
    "BGE_M3_PATH",
    str(Path.home() / ".cache" / "modelscope" / "models" / "BAAI--bge-m3" / "snapshots" / "master"),
)

EMBED_DIM = 1024
EMBED_MODEL_NAME = "bge-m3"
EMBED_MODEL_REPO = "BAAI/bge-m3"
EMBED_MODEL_VERSION = "master"


class Embedder:
    """bge-m3 稠密向量编码器（FlagEmbedding 官方实现）。"""

    def __init__(self, model_path: str = DEFAULT_MODEL_PATH) -> None:
        from FlagEmbedding import BGEM3FlagModel

        self._model = BGEM3FlagModel(model_path, use_fp16=False)

    def encode(self, texts: list[str], batch_size: int = 8) -> list[list[float]]:
        """批量编码，返回 list[list[float]]，每个向量 1024 维。"""
        if not texts:
            return []
        out = self._model.encode(
            texts,
            batch_size=batch_size,
            max_length=512,
            return_dense=True,
            return_sparse=False,
            return_colbert_vecs=False,
        )
        dense = out["dense_vecs"]
        return [list(map(float, vec)) for vec in dense]


@lru_cache
def get_embedder() -> Embedder:
    """向量编码器单例。"""
    return Embedder()
