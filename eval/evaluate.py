"""一键评测：跑四组检索方案，输出 Top-5 命中率。

用法（项目根目录）：
    venv\\Scripts\\python eval\\evaluate.py [eval_set.json]

命中率口径：对"有标准出处"的题目，看标准出处是否出现在检索 Top-5 的来源文件中。
拒答题（source 为空）不参与命中率计算，另按"是否拒答"单独评估。
"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from packages.rag.hybrid import bm25_search, hybrid_search, rrf_only_search
from packages.rag.retrieve import search as vector_search

DEFAULT_EVAL_SET = Path(__file__).resolve().parent / "eval_set.json"


def load_eval_set(path: str | Path) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def hit_rate(eval_set: list[dict], search_fn, top_k: int = 5) -> tuple[float, int]:
    """返回 (命中率, 有出处题目数)。"""
    items = [x for x in eval_set if x.get("source")]
    if not items:
        return 0.0, 0
    hits = 0
    for x in items:
        results = search_fn(x["question"], top_k=top_k)
        sources = [r["meta"].get("source_file") for r in results]
        if x["source"] in sources:
            hits += 1
    return hits / len(items), len(items)


def run(eval_path: str | Path = DEFAULT_EVAL_SET) -> None:
    eval_set = load_eval_set(eval_path)
    print(f"评测集：{len(eval_set)} 条（含 {sum(1 for x in eval_set if x.get('is_reject'))} 条拒答）\n")

    methods = {
        "①纯向量": vector_search,
        "②纯BM25": bm25_search,
        "③RRF融合": rrf_only_search,
        "④融合+重排": hybrid_search,
    }

    print(f"{'方案':<10}{'命中率':>10}{'命中/题数':>12}{'耗时':>10}")
    print("-" * 44)
    for name, fn in methods.items():
        t0 = time.time()
        rate, n = hit_rate(eval_set, fn)
        dt = time.time() - t0
        print(f"{name:<10}{rate:>9.1%}{'':>2}{n:>4} 题{dt:>8.1f}s")


if __name__ == "__main__":
    run(sys.argv[1] if len(sys.argv) > 1 else DEFAULT_EVAL_SET)
