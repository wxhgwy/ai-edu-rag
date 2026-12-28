"""流式首字延迟实测：逐题记录「提问→第一个增量字符」的耗时。

口径：正式计时前先做一次预热（加载 bge 模型、建立 API 连接、排除服务端首次冷启动），
预热请求不计入结果；随后按评测集前 n 道有依据题顺序测量。

用法：python -u scripts/measure_stream.py [题数，默认 10]
输出：data/_stream_latency.json（不打进 git）并打印均值 / P50 / P95。
"""
import json
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from packages.common.config import get_settings
from packages.rag.ask import answer_stream

SET_PATH = ROOT / "eval" / "eval_set.json"
OUT = ROOT / "data" / "_stream_latency.json"


def pct(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    idx = min(len(values) - 1, int(round(p * (len(values) - 1))))
    return sorted(values)[idx]


def main() -> int:
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 10
    items = [x for x in json.load(open(SET_PATH, encoding="utf-8")) if not x.get("is_reject")][:n]

    # 预热（不计时）：一次完整流式问答，覆盖 bge 模型加载、检索、API 建连与服务端首次冷启动
    t_warm = time.perf_counter()
    for _ev in answer_stream(items[0]["question"]):
        pass
    print(f"预热完成 {round((time.perf_counter() - t_warm) * 1000)}ms（不计入结果）")

    rows = []
    for it in items:
        t0 = time.perf_counter()
        first_ms = None
        total_chars = 0
        done_text = ""
        for ev in answer_stream(it["question"]):
            if ev["type"] == "delta":
                if first_ms is None:
                    first_ms = (time.perf_counter() - t0) * 1000
                total_chars += len(ev["text"])
            elif ev["type"] == "done":
                done_text = ev.get("answer", "")
        total_ms = (time.perf_counter() - t0) * 1000
        rows.append({"id": it["id"], "first_ms": round(first_ms or total_ms), "total_ms": round(total_ms), "chars": total_chars})
        print(f"{it['id']} 首字 {rows[-1]['first_ms']}ms 全文 {rows[-1]['total_ms']}ms {total_chars}字 | {it['question'][:24]}")

    firsts = [r["first_ms"] for r in rows]
    totals = [r["total_ms"] for r in rows]
    print("\n== 汇总 ==")
    print(f"首字延迟：均值 {statistics.mean(firsts):.0f}ms｜P50 {pct(firsts, 0.5):.0f}ms｜P95 {pct(firsts, 0.95):.0f}ms")
    print(f"全文延迟：均值 {statistics.mean(totals):.0f}ms｜P95 {pct(totals, 0.95):.0f}ms")

    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(
        json.dumps(
            {
                "model": get_settings().llm_model,
                "n": len(rows),
                "first_mean_ms": round(statistics.mean(firsts)),
                "first_p50_ms": round(pct(firsts, 0.5)),
                "first_p95_ms": round(pct(firsts, 0.95)),
                "total_mean_ms": round(statistics.mean(totals)),
                "total_p95_ms": round(pct(totals, 0.95)),
                "rows": rows,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"明细已写入：{OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
