"""一键评测：四组检索消融 + 延迟统计 + 拒答阈值标定。

用法（项目根目录）：
    venv\\Scripts\\python.exe eval\\evaluate.py [eval_set.json]

输出：
1. 四组检索方案（纯向量 / 纯 BM25 / RRF 融合 / 融合+重排）的 Top-5 命中率与耗时；
2. 有依据题与拒答题的「最高相关度」分布，用于标定拒答阈值；
3. 按标定阈值与默认 0.35 分别计算拒答正确率与有依据题误拒率；
4. 明细写入 eval/eval_report.json，供论文引用与复现。

命中率口径：对「有标准出处」的题目，看标准出处是否出现在检索 Top-5 的来源文件中。
每道题只跑一遍四组检索，四组结果与拒答分数复用同一次调用，避免重复推理。
"""
import json
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from packages.agents.asking import detect_course
from packages.rag.graph import graph_search
from packages.rag.hybrid import DEFAULT_FUSION_K, bm25_search, hybrid_search, rrf_only_search
from packages.rag.retrieve import search as vector_search

DEFAULT_EVAL_SET = Path(__file__).resolve().parent / "eval_set.json"
REPORT_PATH = Path(__file__).resolve().parent / "eval_report.json"
TOP_K = 5
DEFAULT_THRESHOLD = 0.35


def load_eval_set(path: str | Path) -> list[dict]:
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    return data["items"] if isinstance(data, dict) else data


def expected_sources(x: dict) -> list[str]:
    """一条题目的可接受出处：多出处命中任一即算对。"""
    if x.get("sources"):
        return list(x["sources"])
    if x.get("source"):
        return [x["source"]]
    return []


def percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    idx = min(len(values) - 1, int(round(p * (len(values) - 1))))
    return sorted(values)[idx]


# 课程范围过滤：问题里能识别出课程时，只在该课程内检索，避免「Python 列表」命中 DSA 的「列表」
USE_COURSE_FILTER = True

METHODS = {
    "①纯向量": lambda q, c: vector_search(q, top_k=TOP_K, course=c),
    "②纯BM25": lambda q, c: bm25_search(q, top_k=TOP_K, course=c),
    "③带权RRF": lambda q, c: rrf_only_search(q, top_k=TOP_K, course=c),
    "④RRF+重排": lambda q, c: hybrid_search(q, top_k=TOP_K, rerank=True, course=c),
    "⑤RRF+图谱": lambda q, c: graph_search(q, top_k=TOP_K, rerank=False, course=c),
}


def run(eval_path: str | Path = DEFAULT_EVAL_SET, report_path: str | Path | None = None) -> dict:
    eval_set = load_eval_set(eval_path)
    if report_path is None:
        stem = Path(eval_path).stem
        report_path = REPORT_PATH if stem == "eval_set" else REPORT_PATH.with_name(
            f"eval_report_{stem.replace('eval_', '')}.json"
        )
    
    n_reject = sum(1 for x in eval_set if x.get("is_reject"))
    n_answer = len(eval_set) - n_reject
    print(f"评测集：{len(eval_set)} 条（有依据 {n_answer} 条 / 拒答 {n_reject} 条）")
    print(f"参数：Top-K={TOP_K}，RRF k={DEFAULT_FUSION_K}\n")

    methods_stat = {
        name: {"hits": 0, "total": 0, "latencies": [], "ranks": [], "per_question": []}
        for name in METHODS
    }
    hybrid_scores: list[dict] = []

    for x in eval_set:
        for name, fn in METHODS.items():
            t0 = time.perf_counter()
            course = detect_course(x["question"]) if USE_COURSE_FILTER else None
            results = fn(x["question"], course)
            ms = (time.perf_counter() - t0) * 1000
            st = methods_stat[name]
            st["latencies"].append(ms)

            sources = [r["meta"].get("source_file") for r in results]
            exp = expected_sources(x)
            if exp:
                st["total"] += 1
                hit = any(e in sources for e in exp)
                rank = next((i + 1 for i, s in enumerate(sources) if s in exp), None)
                st["hits"] += int(hit)
                st["ranks"].append(rank)
                st["per_question"].append(
                    {
                        "id": x["id"],
                        "question": x["question"],
                        "expected": exp,
                        "hit": hit,
                        "rank": rank,
                        "top1": sources[0] if sources else None,
                    }
                )

            if name == "④RRF+重排":
                hybrid_scores.append(
                    {
                        "id": x["id"],
                        "question": x["question"],
                        "is_reject": bool(x.get("is_reject")),
                        "top_score": round(results[0]["score"], 4) if results else 0.0,
                        # 与线上 answer() 的拒答判据保持一致：取 Top-5 里最高向量余弦（不是第 1 条结果的余弦）
                        "vec_score": round(max((r.get("vec_score", 0.0) for r in results), default=0.0), 4),
                        "top_file": sources[0] if sources else None,
                    }
                )

    # ---- 1. 五组消融 ----
    print(f"{'方案':<12}{'Top-5命中':>12}{'命中/题':>12}{'均值':>10}{'P95':>10}")
    print("-" * 60)
    report: dict = {
        "eval_set_size": len(eval_set),
        "answerable": n_answer,
        "reject": n_reject,
        "top_k": TOP_K,
        "fusion_k": DEFAULT_FUSION_K,
        "course_filter": USE_COURSE_FILTER,
        "methods": {},
    }
    for name, st in methods_stat.items():
        rate = st["hits"] / st["total"] if st["total"] else 0.0
        mean_ms = statistics.mean(st["latencies"])
        p95 = percentile(st["latencies"], 0.95)
        print(
            f"{name:<12}{rate:>11.1%}{'':>2}{st['hits']:>3}/{st['total']:<6}"
            f"{mean_ms:>8.0f}ms{p95:>8.0f}ms"
        )
        report["methods"][name] = {
            "top5_hit_rate": round(rate, 4),
            "hits": st["hits"],
            "total": st["total"],
            "latency_mean_ms": round(mean_ms, 1),
            "latency_p95_ms": round(p95, 1),
            "per_question": st["per_question"],
        }

    rrf_rate = report["methods"]["③带权RRF"]["top5_hit_rate"]
    base = report["methods"]["①纯向量"]["top5_hit_rate"]
    rerank_rate = report["methods"]["④RRF+重排"]["top5_hit_rate"]
    graph_rate = report["methods"]["⑤RRF+图谱"]["top5_hit_rate"]
    print(f"\n带权 RRF vs 纯向量：{(rrf_rate - base) * 100:+.1f} pp（任务书要求 ≥ +10pp）")
    print(f"重排 vs 不重排：{(rerank_rate - rrf_rate) * 100:+.1f} pp（如实报告，有无提升均可）")
    print(f"加知识图谱 vs 不加：{(graph_rate - rrf_rate) * 100:+.1f} pp（如实报告，有无提升均可）")

    # ---- 2. 拒答阈值标定（两种信号分开标定）----
    def calibrate(key: str, label: str) -> dict:
        pos = [d[key] for d in hybrid_scores if not d["is_reject"]]
        neg = [d[key] for d in hybrid_scores if d["is_reject"]]
        pos_min = min(pos) if pos else 0.0
        neg_max = max(neg) if neg else 0.0
        suggested = round((pos_min + neg_max) / 2, 3)
        print(f"\n== 拒答阈值标定：{label} ==")
        print(f"有依据题 最低 {pos_min:.3f} / 中位 {statistics.median(pos) if pos else 0:.3f}")
        print(f"拒答题   最高 {neg_max:.3f} / 中位 {statistics.median(neg) if neg else 0:.3f}")
        print(f"建议阈值 {suggested:.3f}")
        grid = []
        lo = max(0.0, round(suggested - 0.2, 2))
        for i in range(9):
            t = round(lo + 0.05 * i, 2)
            correct = sum(1 for d in hybrid_scores if (d[key] < t) == d["is_reject"])
            grid.append({"threshold": t, "accuracy": round(correct / len(hybrid_scores), 3)})
        best = max(grid, key=lambda g: (g["accuracy"], g["threshold"]))
        print(f"按 0.05 步长扫描，最优阈值 {best['threshold']:.2f}（分类准确率 {best['accuracy']:.1%}）")
        return {
            "pos_min": round(pos_min, 4),
            "pos_median": round(statistics.median(pos), 4) if pos else 0.0,
            "neg_max": round(neg_max, 4),
            "neg_median": round(statistics.median(neg), 4) if neg else 0.0,
            "suggested_threshold": suggested,
            "best_threshold": best["threshold"],
            "best_accuracy": best["accuracy"],
            "grid": grid,
        }

    cal_rerank = calibrate("top_score", "重排分数（开启重排时用）")
    cal_vector = calibrate("vec_score", "向量余弦（关闭重排时用）")

    # ---- 3. 拒答正确率 ----
    print("\n== 拒答效果 ==")

    def rejection(key: str, t: float) -> dict:
        rej_ok = sum(1 for d in hybrid_scores if d["is_reject"] and d[key] < t)
        false_rej = sum(1 for d in hybrid_scores if not d["is_reject"] and d[key] < t)
        rej_acc = rej_ok / n_reject if n_reject else 0.0
        fr_rate = false_rej / n_answer if n_answer else 0.0
        label = "重排分数" if key == "top_score" else "向量余弦"
        print(
            f"{label} 阈值 {t:.2f}：拒答正确率 {rej_acc:.1%}（{rej_ok}/{n_reject}）"
            f"｜有依据题误拒率 {fr_rate:.1%}（{false_rej}/{n_answer}）"
        )
        return {
            "signal": label,
            "threshold": t,
            "reject_accuracy": round(rej_acc, 4),
            "reject_ok": rej_ok,
            "reject_total": n_reject,
            "false_reject_rate": round(fr_rate, 4),
            "false_reject": false_rej,
            "answer_total": n_answer,
        }

    report["rejection"] = {
        "rerank": rejection("top_score", cal_rerank["best_threshold"]),
        "vector": rejection("vec_score", cal_vector["best_threshold"]),
    }

    # Top-5 里最高分命中的题平均排名，可看重排效果
    ranks = [r for r in methods_stat["④RRF+重排"]["ranks"] if r]
    if ranks:
        print(f"\n命中题在 Top-5 中的平均位次：{statistics.mean(ranks):.2f}")

    report["calibration"] = {
        "rerank_score": cal_rerank,
        "vector_cosine": cal_vector,
        "details": hybrid_scores,
    }
    report["generated_at"] = time.strftime("%Y-%m-%d %H:%M:%S")

    with open(report_path, "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2)
    print(f"\n明细已写入：{report_path}")

    # 未命中清单（便于难例分析）
    for name in ("③带权RRF", "⑤RRF+图谱"):
        miss = [p for p in report["methods"][name]["per_question"] if not p["hit"]]
        if miss:
            print(f"\n{name} 未命中 {len(miss)} 题：")
            for p in miss:
                print(f"  {p['id']} 期望 {p['expected']}｜实际 Top1 {p['top1']}｜{p['question'][:36]}")
    return report


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    out = next((a.split("=", 1)[1] for a in sys.argv[1:] if a.startswith("--out=")), None)
    USE_COURSE_FILTER = "--no-course-filter" not in sys.argv
    run(args[0] if args else DEFAULT_EVAL_SET, out)
