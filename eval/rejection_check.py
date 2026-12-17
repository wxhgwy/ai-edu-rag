"""拒答实测：走线上 answer() 同一条路径（hybrid_search → Top-5 里最高向量余弦 < 阈值即拒答）。

用法：python -u eval/rejection_check.py [eval/eval_200.json]
输出：eval/rejection_report_200.json（默认按传入卷名命名）

说明：`eval/evaluate.py` 的阈值标定列用的是「RRF 第 1 条结果的余弦」，而线上 `answer()`
取的是「Top-5 里最高余弦」，两者口径不同。本脚本以线上口径复测，并扫阈值看有没有更优取值。
"""
import json
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from packages.agents.asking import detect_course  # noqa: E402
from packages.common.config import get_settings  # noqa: E402
from packages.rag.hybrid import hybrid_search  # noqa: E402


def main() -> int:
    set_path = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "eval" / "eval_200.json"
    if not set_path.is_absolute():
        set_path = ROOT / set_path
    report_path = ROOT / "eval" / f"rejection_report_{set_path.stem.replace('eval_', '')}.json"
    items = json.load(open(set_path, encoding="utf-8"))
    s = get_settings()
    thr = s.rag_reject_vector_threshold

    rows = []
    t0 = time.time()
    for x in items:
        course = detect_course(x["question"]) if s.rag_course_filter else None
        res = hybrid_search(x["question"], top_k=5, rerank=s.rag_rerank, course=course)
        top = max((r.get("vec_score", 0.0) for r in res), default=0.0)
        is_rej = bool(x.get("is_reject"))
        rejected = (not res) or top < thr
        rows.append({"id": x["id"], "question": x["question"], "is_reject": is_rej,
                     "top_vec": round(top, 4), "decided_reject": rejected,
                     "correct": rejected == is_rej})
        print(f"{str(x['id']):>4} {'拒答' if is_rej else '有依据'} top={top:.3f} -> {'拒答' if rejected else '作答'}",
              flush=True)
    print(f"\n{len(rows)} 题耗时 {time.time() - t0:.0f}s")

    rej = [r for r in rows if r["is_reject"]]
    ans = [r for r in rows if not r["is_reject"]]
    rej_ok = sum(1 for r in rej if r["decided_reject"])
    false_rej = sum(1 for r in ans if r["decided_reject"])
    acc = (rej_ok + len(ans) - false_rej) / len(rows)

    scan = []
    for t in [round(0.50 + 0.01 * i, 2) for i in range(26)]:
        ok = sum(1 for r in rej if r["top_vec"] < t)
        fr = sum(1 for r in ans if r["top_vec"] < t)
        scan.append({"threshold": t, "reject_accuracy": round(ok / len(rej), 4) if rej else 0.0,
                     "false_reject_rate": round(fr / len(ans), 4) if ans else 0.0,
                     "overall_accuracy": round((ok + len(ans) - fr) / len(rows), 4)})
    best = max(scan, key=lambda g: (g["overall_accuracy"], -g["false_reject_rate"]))

    print(f"\n== 线上口径（阈值 {thr}，Top-5 最高余弦）==")
    print(f"拒答正确率 {rej_ok}/{len(rej)} = {rej_ok/len(rej):.1%}")
    print(f"有依据题误拒 {false_rej}/{len(ans)} = {false_rej/len(ans):.1%}")
    print(f"整体判对 {rej_ok + len(ans) - false_rej}/{len(rows)} = {acc:.1%}")
    print(f"有依据题 top_vec 最低: {min(r['top_vec'] for r in ans):.3f}；拒答题 top_vec 最高: {max(r['top_vec'] for r in rej):.3f}")
    print(f"扫描最优阈值 {best['threshold']}：拒答正确 {best['reject_accuracy']:.1%}，误拒 {best['false_reject_rate']:.1%}，整体 {best['overall_accuracy']:.1%}")
    print("误拒题:", [(r["id"], r["top_vec"], r["question"][:30]) for r in ans if r["decided_reject"]])
    print("漏拒题:", [(r["id"], r["top_vec"], r["question"][:30]) for r in rej if not r["decided_reject"]])

    report = {
        "eval_set": set_path.name,
        "threshold": thr,
        "n_total": len(rows), "n_reject": len(rej), "n_answerable": len(ans),
        "reject_ok": rej_ok, "reject_accuracy": round(rej_ok / len(rej), 4) if rej else 0.0,
        "false_reject": false_rej, "false_reject_rate": round(false_rej / len(ans), 4) if ans else 0.0,
        "overall_accuracy": round(acc, 4),
        "answerable_min_top_vec": min(r["top_vec"] for r in ans),
        "reject_max_top_vec": max(r["top_vec"] for r in rej),
        "answerable_median_top_vec": round(statistics.median([r["top_vec"] for r in ans]), 4),
        "threshold_scan": scan, "best_threshold": best,
        "false_reject_ids": [r["id"] for r in ans if r["decided_reject"]],
        "missed_reject_ids": [r["id"] for r in rej if not r["decided_reject"]],
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "rows": rows,
    }
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("明细已写入：", report_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())