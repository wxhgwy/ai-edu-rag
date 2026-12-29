"""评测集补充材料与工程检查入口测试。"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_answer_keys_cover_eval_200():
    eval_items = json.loads((ROOT / "eval" / "eval_200.json").read_text(encoding="utf-8"))
    keys = json.loads((ROOT / "eval" / "eval_answer_keys.json").read_text(encoding="utf-8"))
    # 作业意图规则不能误伤 200 条正常评测题（服务端兜底不能把概念题转成作业提示）
    from packages.rag.guard import detect_homework_intent

    assert all(detect_homework_intent(q["question"]) is None for q in eval_items)
    items = keys["items"]
    assert len(items) == len(eval_items) == 200
    assert sum(1 for v in items.values() if v["is_reject"]) == 30
    for q in eval_items:
        entry = items[str(q["id"])]
        assert entry["answer_points"], f"题 {q['id']} 缺少答案要点"
        if not q.get("is_reject"):
            assert entry["source_file"] and entry["answer_points"]


def test_check_entrypoints_exist():
    assert (ROOT / "Makefile").exists()
    assert (ROOT / "check.bat").exists()
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    assert "check:" in makefile and "--cov=packages" in makefile

    # 原文定位只对纯文本来源做高亮，PDF/Office 二进制走文本块兜底
    from packages.rag.source_viewer import is_plain_text_suffix

    assert is_plain_text_suffix(".md") and is_plain_text_suffix(".py")
    assert not is_plain_text_suffix(".pdf") and not is_plain_text_suffix(".docx")
