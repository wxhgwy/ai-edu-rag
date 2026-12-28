"""pytest 公共配置：按依赖自动跳过集成测试。

- `@pytest.mark.db`：需要已初始化的 PostgreSQL（含 chunks 等表与 338 份语料）。
- `@pytest.mark.model`：需要本地 bge-m3 模型（见 README“模型下载”）。
- 没有数据库 / 模型时默认跳过并给出原因，纯单元测试仍全部执行；
  设置环境变量 RAG_TEST_STRICT=1 可取消自动跳过，按真实失败处理。
"""
import os
from pathlib import Path

import pytest
from sqlalchemy import text

DEFAULT_BGE_M3 = Path.home() / ".cache" / "modelscope" / "models" / "BAAI--bge-m3" / "snapshots" / "master"


def _db_ready() -> bool:
    """数据库能连上、chunks 表存在且语料已入库（测试的 DB 依赖基本都建立在已入库数据上）。"""
    try:
        from packages.common.database import engine

        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
            has_chunks = conn.execute(text("SELECT to_regclass('public.chunks')")).scalar()
            if not has_chunks:
                return False
            count = conn.execute(text("SELECT count(*) FROM chunks")).scalar() or 0
            return count >= 1700
    except Exception:
        return False


def _model_ready() -> bool:
    path = Path(os.environ.get("BGE_M3_PATH", str(DEFAULT_BGE_M3)))
    return (path / "config.json").exists()


def pytest_collection_modifyitems(config, items):
    strict = os.environ.get("RAG_TEST_STRICT") == "1"
    db_ok = True if strict else _db_ready()
    model_ok = True if strict else _model_ready()
    for item in items:
        if "db" in item.keywords and not db_ok:
            item.add_marker(pytest.mark.skip(reason="需要已初始化的 PostgreSQL 与 338 份已入库语料（见 README）"))
        if "model" in item.keywords and not model_ok:
            item.add_marker(pytest.mark.skip(reason="需要本地 bge-m3 模型（见 README 模型下载）"))
