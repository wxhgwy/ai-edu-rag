"""RAGAS 忠实度（faithfulness）实测：对评测集的有依据题跑 ragas.evaluate。

口径：
- 样本：eval_set.json（基础卷）+ eval_hard.json（难题卷）里所有非拒答题；
- 回答：直接调用线上 answer() 生成（与系统实际输出一致）；
- retrieved_contexts：回答里实际引用到的 chunk 原文（citations[].content）；
- 判分：ragas.metrics.Faithfulness（ragas 0.4.3，LLM 裁判 = .env 里配置的模型，经 llm_factory 走 OpenAI 兼容接口）。

用法：python -u eval/ragas_eval.py [题数，0 = 全部，默认 0] [--set=eval/eval_200.json] [--workers=2]
（--workers 默认 2：部分 OpenAI 兼容网关并发一高就限流重试，16 并发反而极慢；网关允许时可调大）
输出：eval/ragas_report.json（--set 指定其它评测集时写 ragas_report_<卷名>.json）
"""
import json
import sys
import time
import warnings
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

warnings.filterwarnings("ignore")

from openai import OpenAI  # noqa: E402

from packages.common.config import get_settings  # noqa: E402
from packages.rag.ask import answer  # noqa: E402
from ragas import evaluate  # noqa: E402
from ragas.dataset_schema import EvaluationDataset, SingleTurnSample  # noqa: E402
from ragas.llms import llm_factory  # noqa: E402
from ragas.metrics import Faithfulness  # noqa: E402
from ragas.run_config import RunConfig  # noqa: E402

REPORT_PATH = ROOT / "eval" / "ragas_report.json"


def load_items(n: int, set_name: str | None = None) -> list[dict]:
    if set_name:  # 指定卷：读入该卷非拒答题，给 n 时均匀抽样
        path = ROOT / set_name if not Path(set_name).is_absolute() else Path(set_name)
        data = json.load(open(path, encoding="utf-8"))
        rows = data["items"] if isinstance(data, dict) else data
        items = []
        for it in rows:
            if it.get("is_reject"):
                continue
            it = dict(it)
            it["_set"] = path.name
            items.append(it)
        if n:
            step = max(1, len(items) // n)
            items = items[::step][:n]
        return items

    items: list[dict] = []
    for name in ("eval_set.json", "eval_hard.json"):
        path = ROOT / "eval" / name
        if not path.exists():
            continue
        data = json.load(open(path, encoding="utf-8"))
        rows = data["items"] if isinstance(data, dict) else data
        for it in rows:
            if it.get("is_reject"):
                continue
            it = dict(it)
            it["_set"] = name
            items.append(it)
    return items[:n] if n else items


def main() -> int:
    args = sys.argv[1:]
    n = int(next((a for a in args if not a.startswith("--")), 0))
    set_arg = next((a.split("=", 1)[1] for a in args if a.startswith("--set=")), None)
    # 并发默认 2：部分 OpenAI 兼容网关并发一高就限流/重试，16 并发反而更慢；网关允许时可 --workers=8
    workers = int(next((a.split("=", 1)[1] for a in args if a.startswith("--workers=")), 2))
    report_path = REPORT_PATH if set_arg is None else REPORT_PATH.with_name(
        f"ragas_report_{Path(set_arg).stem.replace('eval_', '')}.json"
    )
    items = load_items(n, set_arg)
    print(f"样本 {len(items)} 题（非拒答题，answer() 真实生成）")

    meta = []
    samples = []
    skipped = []
    for it in items:
        t0 = time.time()
        resp = answer(it["question"], scene="concept")
        text = resp.get("answer") or ""
        ctxs = [c["content"] for c in (resp.get("citations") or [])]
        print(f"{it['id']:>3} {'REJECT' if resp.get('rejected') else 'OK'} "
              f"ctx={len(ctxs)} {round(time.time() - t0, 1)}s | {it['question'][:26]}")
        meta.append({
            "id": it["id"], "set": it["_set"], "question": it["question"],
            "rejected": bool(resp.get("rejected")), "n_contexts": len(ctxs),
            "answer_head": text[:80],
        })
        if resp.get("rejected") or not ctxs:
            skipped.append(it["id"])
            meta[-1]["faithfulness"] = None
            continue
        samples.append(SingleTurnSample(user_input=it["question"], response=text, retrieved_contexts=ctxs))

    s = get_settings()
    client = OpenAI(api_key=s.dashscope_api_key, base_url=s.llm_base_url)
    # 裁判模型复用 .env 配置的模型（当前为 qwen3.7-flash）：
    # - 必须关思考（enable_thinking=False），否则推理内容把 JSON 输出截断（IncompleteOutputException）
    # - max_tokens 给足，避免长答案的判定 JSON 被截断
    llm = llm_factory(s.llm_model, client=client, max_tokens=4096, temperature=0.1,
                      extra_body={"enable_thinking": False})

    ds = EvaluationDataset(samples=samples)
    t0 = time.time()
    print(f"ragas 判分：{len(samples)} 个样本，workers={workers}，timeout=90s，max_retries=2")
    run_config = RunConfig(max_workers=workers, timeout=90, max_retries=2)
    res = evaluate(ds, metrics=[Faithfulness(llm=llm)], raise_exceptions=False, run_config=run_config)
    df = res.to_pandas()
    print(f"ragas 判分完成 {round(time.time() - t0, 1)}s")

    # 把 per-question 分数回填 meta：meta 里没有 faithfulness 键的是参与判分的样本；
    # 键存在且为 None 的是跳过（拒答/无引用）的样本
    idx = 0
    for m in meta:
        if "faithfulness" in m:
            continue
        m["faithfulness"] = float(df.iloc[idx]["faithfulness"])
        idx += 1

    import math

    vals = [m["faithfulness"] for m in meta
            if m.get("faithfulness") is not None and not math.isnan(m["faithfulness"])]
    nan_ids = [m["id"] for m in meta
               if m.get("faithfulness") is not None and math.isnan(m["faithfulness"])]
    mean = sum(vals) / len(vals) if vals else 0.0
    print("\n== 汇总 ==")
    print(f"有效样本 {len(vals)} 题（拒答/无引用跳过 {len(skipped)} 题；判分失败 NaN {len(nan_ids)} 题）")
    if nan_ids:
        print("NaN 题号:", nan_ids)
    print(f"RAGAS Faithfulness 均值：{mean:.4f}（任务要求 ≥0.80）")
    if vals:
        print(f"min {min(vals):.3f} / max {max(vals):.3f} / <0.8 的题数 {sum(1 for v in vals if v < 0.8)}")

    report = {
        "metric": "ragas.metrics.Faithfulness",
        "ragas_version": __import__("ragas").__version__,
        "judge_model": s.llm_model,
        "n_samples": len(vals),
        "skipped": skipped,
        "nan_ids": nan_ids,
        "mean_faithfulness": round(mean, 4),
        "pass_0_80": bool(mean >= 0.80),
        "n_below_0_8": sum(1 for v in vals if v < 0.8),
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "per_question": meta,
    }
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n明细已写入：{report_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())