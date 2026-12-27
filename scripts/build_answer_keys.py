"""为 200 条评测题生成标准出处要点参考文件 eval/eval_answer_keys.json。

- 有依据题：从该题标准出处文本块中按问题关键词重叠抽取原句要点，附来源文件与 chunk_id。
- 拒答题：标记 is_reject 与“知识库无答案，应明确拒答并转导师工单”的判定要点，不出处。
- 纯本地规则抽取，不调用大模型；供导师审核、引用抽检与评测集说明使用。

用法（项目根目录）：
    venv\\Scripts\\python scripts\\build_answer_keys.py
"""
import json
import re
import sys
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

import jieba  # noqa: E402
from sqlalchemy import select  # noqa: E402

from packages.common.database import SessionLocal  # noqa: E402
from packages.rag.models import Chunk  # noqa: E402

EVAL_PATH = PROJECT_ROOT / "eval" / "eval_200.json"
OUT_PATH = PROJECT_ROOT / "eval" / "eval_answer_keys.json"
_SENT_RE = re.compile(r"(?<=[。！？!?；;\n])")
_STOP = {"的", "了", "是", "在", "和", "与", "有", "什么", "怎么", "如何", "为什么", "哪些", "哪个", "多少", "吗", "呢", "啊", "？", "。", "，", "、", "：", "；", "（", "）", "(", ")", " "}


def _tokens(text: str) -> set[str]:
    return {t.strip().lower() for t in jieba.lcut(text or "") if t.strip() and t.strip() not in _STOP and len(t.strip()) > 1}


def _split_sents(text: str) -> list[str]:
    return [s.strip() for s in _SENT_RE.split(text or "") if s and s.strip()]


def main() -> None:
    eval_items = json.loads(EVAL_PATH.read_text(encoding="utf-8"))
    with SessionLocal() as db:
        rows = db.execute(select(Chunk.id, Chunk.content, Chunk.meta)).all()
    by_file: dict[str, list[dict]] = {}
    for cid, content, meta in rows:
        sf = (meta or {}).get("source_file", "")
        by_file.setdefault(sf, []).append({"chunk_id": int(cid), "content": content or "", "meta": meta or {}})

    items: dict[str, dict] = {}
    stats = {"reject": 0, "answerable": 0, "missing_source": 0, "points_total": 0}
    for q in eval_items:
        qid = str(q["id"])
        if q.get("is_reject"):
            items[qid] = {
                "id": q["id"],
                "question": q["question"],
                "is_reject": True,
                "sources": [],
                "answer_points": ["知识库中没有可靠依据，应明确拒答并转导师工单，禁止凭模型记忆作答"],
            }
            stats["reject"] += 1
            continue
        sources = list(q.get("sources") or [q.get("source") or ""])
        sources = [s for s in sources if s]
        candidates: list[dict] = []
        for s in sources:
            candidates.extend(by_file.get(s, []))
        if not candidates:
            # 兜底：按来源文件名关键词在全部文档中找同名或近似文件
            for sf, chunks in by_file.items():
                if any(Path(s).stem and Path(s).stem in sf for s in sources):
                    candidates.extend(chunks)
        if not candidates:
            items[qid] = {
                "id": q["id"], "question": q["question"], "is_reject": False,
                "sources": sources, "answer_points": [], "note": "未在知识库定位到来源文件",
            }
            stats["missing_source"] += 1
            stats["answerable"] += 1
            continue
        q_tokens = _tokens(q["question"])
        # 选与问题词重叠最多的文本块
        best = max(candidates, key=lambda c: len(q_tokens & _tokens(c["content"])))
        sents = _split_sents(best["content"])
        ranked = sorted(
            enumerate(sents),
            key=lambda it: (-len(q_tokens & _tokens(it[1])), it[0]),
        )
        points: list[str] = []
        for _, sent in ranked:
            clean = re.sub(r"\s+", " ", sent).strip()
            if len(clean) < 8 or clean in points:
                continue
            if len(clean) > 160:
                clean = clean[:158] + "…"
            points.append(clean)
            if len(points) >= 3 or sum(len(p) for p in points) >= 260:
                break
        if not points:
            points = [re.sub(r"\s+", " ", best["content"]).strip()[:200]]
        items[qid] = {
            "id": q["id"],
            "question": q["question"],
            "is_reject": False,
            "sources": sources,
            "source_file": best["meta"].get("source_file", ""),
            "chunk_id": best["chunk_id"],
            "answer_points": points,
        }
        stats["answerable"] += 1
        stats["points_total"] += len(points)

    out = {
        "note": "评测题标准出处与答案要点参考：由 scripts/build_answer_keys.py 从标准出处文本块按问题关键词抽取原句，供导师审核与引用抽检使用，非大模型生成。",
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "total": len(items),
        "stats": stats,
        "items": items,
    }
    OUT_PATH.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"ANSWER_KEYS_OK：{len(items)} 题（有依据 {stats['answerable']}，拒答 {stats['reject']}，"
          f"缺来源 {stats['missing_source']}），要点句 {stats['points_total']} 条 -> {OUT_PATH}")


if __name__ == "__main__":
    main()
