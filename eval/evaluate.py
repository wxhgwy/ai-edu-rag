"""一键评测：四组检索消融 + 延迟统计 + 拒答阈值标定。

用法（项目根目录）：
    venv\\Scripts\\python.exe eval\\evaluate.py [eval_set.json]

输出：
1. 四组检索方案（纯向量 / 纯 BM25 / RRF 融合 / 融合+重排）的 Top-5 命中率与耗时；
2. 有依据题与拒答题的「最高相关度」分布，用于标定拒答阈值；
3. 按当前阈值计算拒答正确率（拒答题被判拒 + 有依据题未被误拒）；
4. 明细写入 eval/eval_report.json，供论文引用与复现。

命中率口径：对「有标准出处」的题目，看标准出处是否出现在检索 Top-5 的来源文件中。
"""
import json
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from packages.rag.hybrid import bm25_search, hybrid_search, rrf_only_search
from packages.rag.retrieve import search as vector_search

DEFAULT_EVAL_SET = Path(__file__).resolve().parent / "eval_set.json"
REPORT_PATH = Path(__file__).resolve().parent / "eval_report.json"


def load_eval_set(path: str | Path) -> list[dict]:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def hit_rate(eval_set: list[dict], search_fn, top_k: int = 5) -> dict:
    """返回 {rate, n, latencies, per_question}。"""
    items = [x for x in eval_set if x.get("source")]
    if not items:
        return {"rate": 0.0, "n": 0, "latencies": [], "per_question": []}

    hits = 0
    latencies: list[float] = []
    per_q: list[dict] = []
    for x in items:
        t0 = time.perf_counter()
        results = search_fn(x["question"], top_k=top_k)
        latencies.append((time.perf_counter() - t0) * 1000)
        sources = [r["meta"].get("source_file") for r in results]
        hit = x["source"] in sources
        hits += int(hit)
        per_q.append(
            {
                "id": x["id"],
                "question": x["question"],
                "expected": x["source"],
                "hit": hit,
                "rank": sources.index(x["source"]) + 1 if hit else None,
                "top1": sources[0] if sources else None,
            }
        )
    return {
        "rate": hits / len(items),
        "n": len(items),
        "hits": hits,
        "latencies": latencies,
        "per_question": per_q,
    }


def percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, int(round(p * (len(ordered) - 1))))
    return ordered[idx]


def calibrate(eval_set: list[dict], top_k: int = 5) -> dict:
    """用融合+重排的 Top-1 分数，区分「有依据题」与「拒答题」的分布。"""
    pos: list[float] = []   # 有依据题的最高分
    neg: list[float] = []   # 拒答题的最高分
    details: list[dict] = []

    for x in eval_set:
        results = hybrid_search(x["question"], top_k=top_k, rerank=True)
        top_score = results[0]["score"] if results else 0.0
        (neg if x.get("is_reject") else pos).append(top_score)
        details.append(
            {
                "id": x["id"],
                "question": x["question"],
                "is_reject": bool(x.get("is_reject")),
                "top_score": round(top_score, 4),
                "top_file": results[0]["meta"].get("source_file") if results else None,
            }
        )

    # 阈值取「有依据题最低分」与「拒答题最高分」之间的中点；若区间不重叠则取中点
    pos_min = min(pos) if pos else 0.0
    neg_max = max(neg) if neg else 0.0
    threshold = round((pos_min + neg_max) / 2, 3)

    # 按候选阈值（0.30~0.55 步长 0.05）算分类准确率，辅助判断
    grid = []
    for t in [round(0.25 + 0.05 * i, 2) for i in range(9)]:
        correct = sum(1 for d in details if (d["top_score"] < t) == d["is_reject"])
        grid.append({"threshold": t, "accuracy": round(correct / len(details), 3)})

    return {
        "pos_min": round(pos_min, 4),
        "pos_median": round(statistics.median(pos), 4) if pos else 0.0,
        "neg_max": round(neg_max, 4),
        "neg_median": round(statistics.median(neg), 4) if neg else 0.0,
        "suggested_threshold": threshold,
        "grid": grid,
        "details": details,
    }


def rejection_accuracy(eval_set: list[dict], threshold: float) -> dict:
    """按给定阈值判断：拒答题是否被拒、有依据题是否被误拒。"""
    reject_ok = 0
    reject_total = 0
    false_reject = 0
    answer_total = 0

    for x in eval_set:
        results = hybrid_search(x["question"], top_k=5, rerank=True)
        top_score = results[0]["score"] if results else 0.0
        predicted_reject = top_score < threshold
        if x.get("is_reject"):
            reject_total += 1
            reject_ok += int(predicted_reject)
        else:
            answer_total += 1
            false_reject += int(predicted_reject)

    return {
        "threshold": threshold,
        "reject_accuracy": round(reject_ok / reject_total, 3) if reject_total else 0.0,
        "reject_ok": reject_ok,
        "reject_total": reject_total,
        "false_reject_rate": round(false_reject / answer_total, 3) if answer_total else 0.0,
        "false_reject": false_reject,
        "answer_total": answer_total,
    }


def run(eval_path: str | Path = DEFAULT_EVAL_SET) -> dict:
    eval_set = load_eval_set(eval_path)
    n_reject = sum(1 for x in eval_set if x.get("is_reject"))
    print(f"评测集：{len(eval_set)} 条（其中拒答题 {n_reject} 条）\n")

    methods = {
        "①纯向量": vector_search,
        "②纯BM25": bm25_search,
        "③RRF融合": rrf_only_search,
        "④融合+重排": hybrid_search,
    }

    report: dict = {"eval_set_size": len(eval_set), "reject_count": n_reject, "methods": {}}

    print(f"{'方案':<14}{'Top-5命中':>12}{'命中/题':>12}{'均值延迟':>12}{'P95延迟':>12}")
    print("-" * 64)
    for name, fn in methods.items():
        r = hit_rate(eval_set, fn)
        mean_ms = statistics.mean(r["latencies"]) if r["latencies"] else 0.0
        p95 = percentile(r["latencies"], 0.95)
        print(
            f"{name:<14}{r['rate']:>11.1%}{'':>2}{r['hits']:>4}/{r['n']:<6}"
            f"{mean_ms:>9.0f}ms{p95:>9.0f}ms"
        )
        report["methods"][name] = {
            "top5_hit_rate": round(r["rate"], 4),
            "hits": r["hits"],
            "total": r["n"],
            "latency_mean_ms": round(mean_ms, 1),
            "latency_p95_ms": round(p95, 1),
            "per_question": r["per_question"],
        }

    # 检索≤1 秒指标的实测结论（以纯向量与 RRF 为准；重排单独说明）
    print()
    print("== 拒答阈值标定（融合+重排 Top-1 分数）==")
    cal = calibrate(eval_set)
    print(f"有依据题 最低分 {cal['pos_min']:.3f} / 中位 {cal['pos_median']:.3f}")
    print(f"拒答题   最高分 {cal['neg_max']:.3f} / 中位 {cal['neg_median']:.3f}")
    print(f"建议阈值 {cal['suggested_threshold']:.3f}")
    print(f"{'阈值':<8}{'分类准确率':>12}")
    for g in cal["grid"]:
        print(f"{g['threshold']:<8}{g['accuracy']:>11.1%}")

    print()
    print("== 按建议阈值评估拒答 ==")
    for t in {cal["suggested_threshold"], 0.35}:
        ra = rejection_accuracy(eval_set, t)
        print(
            f"阈值 {t:.2f}：拒答正确率 {ra['reject_accuracy']:.1%}"
            f"（{ra['reject_ok']}/{ra['reject_total']}）"
            f"｜有依据题误拒率 {ra['false_reject_rate']:.1%}"
            f"（{ra['false_reject']}/{ra['answer_total']}）"
        )
        report.setdefault("rejection", {})[f"{t:.2f}"] = ra

    report["calibration"] = {
        "pos_min": cal["pos_min"],
        "pos_median": cal["pos_median"],
        "neg_max": cal["neg_max"],
        "neg_median": cal["neg_median"],
        "suggested_threshold": cal["suggested_threshold"],
        "grid": cal["grid"],
        "details": cal["details"],
    }
    report["generated_at"] = time.strftime("%Y-%m-%d %H:%M:%S")

    with open(REPORT_PATH, "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2)
    print(f"\n明细已写入：{REPORT_PATH}")
    return report


if __name__ == "__main__":
    run(sys.argv[1] if len(sys.argv) > 1 else DEFAULT_EVAL_SET)
