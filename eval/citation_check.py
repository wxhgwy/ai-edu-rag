"""引用正确率抽检：回答里每个带 [n] 的句子，是否真的被它引用的片段支撑。

口径（与 grounding 同口径，可复现）：
- 把回答按句切分，取含 [n] 的句子；
- 对该句与它引用的每个 chunk 算 bge-m3 余弦，取最大值；
- ≥0.65 记为「有支撑」，否则记为「无支撑」；
- 引用正确率 = 有支撑的引用句 / 全部引用句。未标引用的句子不计入分母，单独统计占比。

用法：python -u eval/citation_check.py [题数，默认 20]
输出：eval/citation_report.json
"""
import json
import re
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from packages.rag.ask import answer
from packages.rag.embed import get_embedder

SET_PATH = ROOT / "eval" / "eval_set.json"
REPORT_PATH = ROOT / "eval" / "citation_report.json"
THRESHOLD = 0.65
_CITE_RE = re.compile(r"\[(\d+)\]")
_SENT_RE = re.compile(r"[^。！？!?；;\n]+[。！？!?；;]?")


def split_sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENT_RE.findall(text) if s.strip()]


def cosine(a: list[float], b: list[float]) -> float:
    num = sum(x * y for x, y in zip(a, b))
    na = sum(x * x for x in a) ** 0.5
    nb = sum(y * y for y in b) ** 0.5
    return num / (na * nb) if na and nb else 0.0


def main() -> int:
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 20
    items = [x for x in json.load(open(SET_PATH, encoding="utf-8")) if not x.get("is_reject")][:n]
    embedder = get_embedder()
    rows = []
    cited_total = 0
    supported_total = 0

    for it in items:
        resp = answer(it["question"], scene="concept")
        text = resp.get("answer") or ""
        cits = resp.get("citations") or []
        # 引用编号 → 片段内容：ask.py 里 citations 已按出现顺序、去重保存，编号即其序号
        # 为稳妥，直接按 citations 顺序重新编号比对
        sents = split_sentences(text)
        sent_rows = []
        for s in sents:
            idxs = [int(m) for m in _CITE_RE.findall(s)]
            idxs = [i for i in idxs if 1 <= i <= len(cits)]
            if not idxs:
                sent_rows.append({"sentence": s[:60], "cited": False, "support": None})
                continue
            clean = _CITE_RE.sub("", s).strip()
            sv = embedder.encode([clean])[0]
            best = 0.0
            for i in idxs:
                cv = embedder.encode([cits[i - 1]["content"]])[0]
                best = max(best, cosine(sv, cv))
            cited_total += 1
            ok = best >= THRESHOLD
            supported_total += int(ok)
            sent_rows.append({"sentence": s[:60], "cited": True, "support": round(best, 3), "ok": ok})
        rows.append(
            {
                "id": it["id"],
                "question": it["question"],
                "rejected": bool(resp.get("rejected")),
                "n_citations": len(cits),
                "n_sentences": len(sents),
                "sentences": sent_rows,
            }
        )
        print(f"{it['id']} 引用{len(cits)} 句{len(sents)} | {it['question'][:28]}")

    rate = supported_total / cited_total if cited_total else 0.0
    uncited = sum(1 for r in rows for s in r["sentences"] if not s["cited"])
    total_sent = sum(len(r["sentences"]) for r in rows)
    print("\n== 汇总 ==")
    print(f"抽检 {len(rows)} 题；引用句 {cited_total} 条，其中有支撑 {supported_total} 条")
    print(f"引用正确率：{rate:.1%}（阈值 {THRESHOLD}，任务要求 ≥85%）")
    print(f"未标引用的句子占比：{uncited}/{total_sent} = {uncited / total_sent:.1%}")
    print(f"平均每问引用数 {statistics.mean(r['n_citations'] for r in rows):.1f}")

    report = {
        "items": len(rows),
        "cited_sentences": cited_total,
        "supported_sentences": supported_total,
        "citation_accuracy": round(rate, 4),
        "threshold": THRESHOLD,
        "uncited_ratio": round(uncited / total_sent, 4) if total_sent else 0.0,
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "rows": rows,
    }
    with open(REPORT_PATH, "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2)
    print(f"\n明细已写入：{REPORT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
