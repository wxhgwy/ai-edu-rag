"""调 RRF 权重：向量路与 BM25 路谁该占更大比重。

做法：每道题只做一次向量检索与一次 BM25（缓存结果），然后用不同权重组合做融合，
比较 Top-5 命中率。这样多组参数只花一次检索的时间。
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from packages.rag.bm25 import get_bm25
from packages.rag.retrieve import search as vector_search

EVAL_SET = ROOT / "eval" / "eval_set.json"
CANDIDATE_K = 20
TOP_K = 5


def weighted_rrf(ranked_lists: list[list[dict]], weights: list[float], k: int = 60) -> list[dict]:
    """带权 RRF：score = Σ weight / (k + rank)。"""
    scores: dict[int, float] = {}
    items: dict[int, dict] = {}
    for lst, w in zip(ranked_lists, weights):
        for rank, item in enumerate(lst):
            iid = item["id"]
            items.setdefault(iid, item)
            scores[iid] = scores.get(iid, 0.0) + w / (k + rank + 1)
    merged = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
    return [{**items[iid], "score": s} for iid, s in merged]


def main() -> None:
    eval_set = json.load(open(EVAL_SET, encoding="utf-8"))
    items = [x for x in eval_set if x.get("source")]

    cached = []
    for x in items:
        vec = vector_search(x["question"], top_k=CANDIDATE_K)
        bm25 = get_bm25().search(x["question"], top_k=CANDIDATE_K)
        cached.append(
            (
                x["source"],
                [{"id": r["id"], "src": r["meta"].get("source_file")} for r in vec],
                [{"id": r["id"], "src": r["meta"].get("source_file")} for r in bm25],
            )
        )
    print(f"检索结果已缓存：{len(cached)} 题\n")

    configs = [
        ("纯向量", 1, 0, 60),
        ("纯BM25", 0, 1, 60),
        ("等权 1:1 k=60", 1, 1, 60),
        ("1:1 k=10", 1, 1, 10),
        ("1:1 k=5", 1, 1, 5),
        ("2:1 k=60", 2, 1, 60),
        ("2:1 k=30", 2, 1, 30),
        ("2:1 k=15", 2, 1, 15),
        ("2:1 k=10", 2, 1, 10),
        ("2:1 k=5", 2, 1, 5),
        ("3:1 k=10", 3, 1, 10),
    ]
    print(f"{'配置':<22}{'Top-5命中':>11}{'命中/题':>12}")
    print("-" * 46)
    for name, wv, wb, k in configs:
        hits = 0
        for source, vec_items, bm25_items in cached:
            merged = weighted_rrf([vec_items, bm25_items], [wv, wb], k=k)
            hits += int(source in [m["src"] for m in merged[:TOP_K]])
        print(f"{name:<22}{hits / len(cached):>10.1%}{hits:>8}/{len(cached):<4}")


if __name__ == "__main__":
    main()
