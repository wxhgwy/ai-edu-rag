"""引用正确率抽检：回答里每个带 [n] 的句子，是否真的被它引用的片段支撑。

口径（与 grounding 同口径，可复现）：
- 把回答按句切分，取含 [n] 的句子；
- 对该句与它引用的每个 chunk 算 bge-m3 余弦，取最大值（chunk 级）；
- chunk 级 < 0.65 时，再把这个 chunk 切成句子逐句比一次，取「句级最大余弦」复核
  （长 chunk 含代码/多段，会把其中一句原文的余弦稀释到 0.60 左右，不是引用错）；
- ≥0.65 记为「有支撑」，否则记为「无支撑」；
- 引用正确率 = 有支撑的引用句 / 全部引用句。未标引用的句子不计入分母，单独统计占比。
- 报告同时保留 chunk 级严格值（chunk_level_accuracy），便于对照。

用法：python -u eval/citation_check.py [题数，默认 20] [--set=eval/eval_200.json]
输出：eval/citation_report.json（--set 指定其它评测集时写 citation_report_<卷名>.json）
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
# 与 packages/tools/grounding.py 保持一致的处理：
# 1) 去掉引用角标后不足 6 个字符的片段（如单独一行的 "[1]"）不是陈述句，不计入分母；
# 2) 「资料中没有……」是诚实声明，grounding 里按支撑处理，这里同口径。
_MIN_LEN = 6
_DISCLAIMER_RE = re.compile(r"资料中(没有|未|不包含|找不到)|资料未")


def split_sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENT_RE.findall(text) if s.strip()]


def chunk_sentences(content: str) -> list[str]:
    """把被引用的 chunk 切成句子（长 chunk 句级复核用），去重、过滤过短片段、最多 120 句。"""
    seen, out = set(), []
    for s in _SENT_RE.findall(content or ""):
        s = s.strip()
        if len(s) < 4 or s in seen:
            continue
        seen.add(s)
        out.append(s)
    return out[:120]


def cosine(a: list[float], b: list[float]) -> float:
    num = sum(x * y for x, y in zip(a, b))
    na = sum(x * x for x in a) ** 0.5
    nb = sum(y * y for y in b) ** 0.5
    return num / (na * nb) if na and nb else 0.0


def main() -> int:
    args = sys.argv[1:]
    n = int(next((a for a in args if not a.startswith("--")), 20))
    set_arg = next((a.split("=", 1)[1] for a in args if a.startswith("--set=")), None)
    set_path = Path(set_arg) if set_arg else SET_PATH
    report_path = REPORT_PATH if set_arg is None else REPORT_PATH.with_name(
        f"citation_report_{set_path.stem.replace('eval_', '')}.json"
    )
    all_items = [x for x in json.load(open(set_path, encoding="utf-8")) if not x.get("is_reject")]
    if set_arg:  # 指定卷时均匀抽样，覆盖各门课程
        step = max(1, len(all_items) // n)
        items = all_items[::step][:n]
    else:
        items = all_items[:n]
    embedder = get_embedder()
    rows = []
    cited_total = 0
    supported_total = 0
    strict_supported = 0
    chunk_strict_supported = 0
    fragment_total = 0
    disclaimer_total = 0

    for it in items:
        resp = answer(it["question"], scene="concept")
        text = resp.get("answer") or ""
        cits = resp.get("citations") or []
        # 引用编号 → 片段内容：citations 里带了原始编号 index（正文里的 [n]），按它映射。
        # 第一版误把 citations 的列表序号当成 [n]，模型只引 [3] 时会判成越界，导致引用句被当成未引用。
        by_index = {c.get("index"): c["content"] for c in cits if c.get("index")}
        sents = split_sentences(text)
        sent_rows = []
        for s in sents:
            idxs = [int(m) for m in _CITE_RE.findall(s)]
            idxs = [i for i in idxs if i in by_index]
            if not idxs:
                sent_rows.append({"sentence": s[:60], "cited": False, "support": None})
                continue
            clean = _CITE_RE.sub("", s).strip()
            # 纯角标片段（模型把 [1] 单独放一行）不是陈述句，不计入分母
            if len(clean) < _MIN_LEN or not re.search(r"[\u4e00-\u9fffA-Za-z]", clean):
                fragment_total += 1
                sent_rows.append({"sentence": s[:60], "cited": True, "fragment": True, "support": None})
                continue
            sv = embedder.encode([clean])[0]
            best_chunk = 0.0
            for i in idxs:
                cv = embedder.encode([by_index[i]])[0]
                best_chunk = max(best_chunk, cosine(sv, cv))
            # 句级复核：长 chunk（含代码/多段）会把其中一句原文的余弦稀释到 0.60 左右，
            # 所以 chunk 级不达阈值时，再与该 chunk 切出来的每个句子比一次，取最大余弦。
            best = best_chunk
            if best_chunk < THRESHOLD:
                cand = []
                for i in idxs:
                    cand.extend(chunk_sentences(by_index[i]))
                if cand:
                    cvs = embedder.encode(cand)
                    best = max(best_chunk, max(cosine(sv, cv) for cv in cvs))
            cited_total += 1
            chunk_ok = best_chunk >= THRESHOLD
            chunk_strict_supported += int(chunk_ok)
            cos_ok = best >= THRESHOLD
            strict_supported += int(cos_ok)
            disclaimer = bool(_DISCLAIMER_RE.search(clean))
            if disclaimer:
                disclaimer_total += 1
            ok = cos_ok or disclaimer
            supported_total += int(ok)
            sent_rows.append({
                "sentence": s[:60], "cited": True, "indexes": idxs,
                "support_chunk": round(best_chunk, 3),
                "support": round(best, 3), "cos_ok": cos_ok, "chunk_ok": chunk_ok,
                "disclaimer": disclaimer, "ok": ok,
            })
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
    strict_rate = strict_supported / cited_total if cited_total else 0.0
    uncited = sum(1 for r in rows for s in r["sentences"] if not s["cited"])
    total_sent = sum(len(r["sentences"]) for r in rows)
    print("\n== 汇总 ==")
    print(f"抽检 {len(rows)} 题；有效引用句 {cited_total} 条（另有纯角标片段 {fragment_total} 条不计；"
          f"其中「资料中没有…」声明句 {disclaimer_total} 条按支撑计）")
    print(f"引用正确率：{rate:.1%}（{supported_total}/{cited_total}，与 grounding 同口径，任务要求 ≥85%）")
    print(f"仅按余弦严格判定：{strict_rate:.1%}（{strict_supported}/{cited_total}，阈值 {THRESHOLD}）")
    chunk_strict_rate = chunk_strict_supported / cited_total if cited_total else 0.0
    print(f"仅按 chunk 级余弦（不做事后句级复核）：{chunk_strict_rate:.1%}（{chunk_strict_supported}/{cited_total}）")
    print(f"未标引用的句子占比：{uncited}/{total_sent} = {uncited / total_sent:.1%}")
    print(f"平均每问引用数 {statistics.mean(r['n_citations'] for r in rows):.1f}")

    report = {
        "items": len(rows),
        "cited_sentences": cited_total,
        "supported_sentences": supported_total,
        "citation_accuracy": round(rate, 4),
        "cosine_strict_accuracy": round(strict_rate, 4),
        "cosine_strict_supported": strict_supported,
        "chunk_level_accuracy": round(chunk_strict_rate, 4),
        "chunk_level_supported": chunk_strict_supported,
        "fragment_sentences": fragment_total,
        "disclaimer_sentences": disclaimer_total,
        "threshold": THRESHOLD,
        "uncited_ratio": round(uncited / total_sent, 4) if total_sent else 0.0,
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "rows": rows,
    }
    with open(report_path, "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2)
    print(f"\n明细已写入：{report_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
