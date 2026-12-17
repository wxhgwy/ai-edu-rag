"""Token 用量与单次成本实测：逐题跑端到端问答，记录每次 LLM 调用的 token。

用法：python -u scripts/cost_report.py [题数，默认 20]
输出：eval/cost_report.json（逐题明细 + 汇总均值/中位/P95），并在终端打印摘要。

口径：
- 每道有依据题会触发 1 次 LLM 调用（答案生成）；拒答/诱导拦截/考试守卫在调 LLM 之前就返回，token 为 0。
- 单价（元/百万 token）取 `.env` 的 LLM_PRICE_IN_PER_M / LLM_PRICE_OUT_PER_M，未配时只报 token。
- 成本按「输入 token × 输入单价 + 输出 token × 输出单价」折算，不含检索/嵌入（本地 CPU，无 API 费用）。
"""
import json
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from packages.common.config import get_settings  # noqa: E402
from packages.llm.usage import estimate_cost, get_ledger  # noqa: E402
from packages.rag.ask import answer  # noqa: E402

SET_PATH = ROOT / "eval" / "eval_200.json"
OUT = ROOT / "eval" / "cost_report.json"


def pct(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    idx = min(len(values) - 1, int(round(p * (len(values) - 1))))
    return sorted(values)[idx]


def main() -> int:
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 20
    settings = get_settings()
    items = [x for x in json.load(open(SET_PATH, encoding="utf-8")) if not x.get("is_reject")]
    # 均匀抽样，覆盖四门课程
    step = max(1, len(items) // n)
    sample = items[::step][:n]

    ledger = get_ledger()
    rows = []
    for i, x in enumerate(sample, 1):
        ledger.reset()
        t0 = time.perf_counter()
        res = answer(x["question"])
        used = time.perf_counter() - t0
        snap = ledger.snapshot()
        rows.append(
            {
                "id": x["id"],
                "course": x.get("course", ""),
                "question": x["question"],
                "rejected": bool(res.get("rejected")),
                "llm_calls": snap["calls"],
                "prompt_tokens": snap["prompt_tokens"],
                "completion_tokens": snap["completion_tokens"],
                "total_tokens": snap["total_tokens"],
                "seconds": round(used, 2),
            }
        )
        print(
            f"[{i}/{len(sample)}] {x['id']} tokens in={snap['prompt_tokens']} out={snap['completion_tokens']} "
            f"calls={snap['calls']} {used:.1f}s",
            flush=True,
        )

    called = [r for r in rows if r["llm_calls"] > 0]
    pin = [r["prompt_tokens"] for r in called]
    pout = [r["completion_tokens"] for r in called]
    pin_m, pout_m = settings.llm_price_in_per_m, settings.llm_price_out_per_m
    per_q_cost = [estimate_cost(r["prompt_tokens"], r["completion_tokens"], pin_m, pout_m) for r in called]

    summary = {
        "model": settings.llm_model,
        "sample_size": len(rows),
        "answered": len(called),
        "price_in_per_million": pin_m,
        "price_out_per_million": pout_m,
        "prompt_tokens": {
            "mean": round(statistics.mean(pin), 1) if pin else 0,
            "median": round(statistics.median(pin), 1) if pin else 0,
            "p95": round(pct(pin, 0.95), 1),
        },
        "completion_tokens": {
            "mean": round(statistics.mean(pout), 1) if pout else 0,
            "median": round(statistics.median(pout), 1) if pout else 0,
            "p95": round(pct(pout, 0.95), 1),
        },
        "total_tokens_per_question": {
            "mean": round(statistics.mean([r["total_tokens"] for r in called]), 1) if called else 0,
            "median": round(statistics.median([r["total_tokens"] for r in called]), 1) if called else 0,
            "p95": round(pct([r["total_tokens"] for r in called], 0.95), 1),
        },
        "cost_per_question_yuan": {
            "mean": round(statistics.mean(per_q_cost), 6) if called else 0,
            "median": round(statistics.median(per_q_cost), 6) if called else 0,
            "p95": round(pct(per_q_cost, 0.95), 6),
        },
        "cost_per_1000_questions_yuan": round(statistics.mean(per_q_cost) * 1000, 4) if called else 0,
    }
    out = {"summary": summary, "rows": rows}
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\n=== 汇总 ===")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print("明细已写入：", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())