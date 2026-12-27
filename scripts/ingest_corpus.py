"""批量入库 data/raw 下各课程文档，带来源/协议/版本元数据。

用法：python scripts/ingest_corpus.py [课程名 ...] [--force]
不传课程名则入库 CORPUS 中全部已配置课程；--force 强制全部重算（如更换向量模型后）。
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from packages.rag.ingest import ingest_directory

RAW = ROOT / "data" / "raw"

# 课程 -> 来源元数据（来源与协议写入每条 chunk 的 meta，供检索与论文口径使用）
CORPUS: dict[str, dict] = {
    "数据结构与算法": {
        "source": "github.com/krahets/hello-algo",
        "license": "CC BY-NC-SA 4.0",
        "doc_version": "main",
    },
    "Python程序设计": {
        "source": "docs.python.org/zh-cn/3/tutorial/",
        "license": "PSF License 2.0 (翻译 CC0)",
        "doc_version": "3.15",
    },
    "计算机网络": {
        "source": "github.com/cworld1/cn-learning",
        "license": "GPL 3.0 + CC BY-NC-SA 4.0",
        "doc_version": "main",
    },
    "产业项目": {
        "source": "github.com/fastapi/full-stack-fastapi-template",
        "license": "MIT",
        "doc_version": "master",
    },
}


def run(course: str, force: bool = False) -> None:
    meta = CORPUS[course]
    d = RAW / course
    if not d.exists():
        print(f"跳过（目录不存在）：{d}")
        return
    result = ingest_directory(d, course, extra_meta=meta, force=force)
    docs = len(result)
    chunks = 0
    updated = 0
    errors = 0
    for name, val in result.items():
        if isinstance(val[0], int):
            chunks += val[0]
            updated += 1 if val[1] else 0
        else:
            errors += 1
            print(f"  ERROR {name}: {val[0]}")
    print(f"[{course}] 文档 {docs} 份 | chunk {chunks} 个 | 本次更新 {updated} | 失败 {errors}")


if __name__ == "__main__":
    args = sys.argv[1:]
    force = "--force" in args
    targets = [a for a in args if a != "--force"] or list(CORPUS)
    for t in targets:
        if t not in CORPUS:
            print(f"未配置课程：{t}")
            continue
        run(t, force=force)
