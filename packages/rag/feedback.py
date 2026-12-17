"""学生端反馈（点赞 / 点踩）：追加写入 data/feedback.jsonl，供导师端查看与统计。"""
import json
import threading
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FEEDBACK_PATH = ROOT / "data" / "feedback.jsonl"
_LOCK = threading.Lock()
VALID_VOTES = {"up", "down"}
_VOTE_CN = {"up": "有帮助", "down": "没帮助"}


def _next_id() -> int:
    if not FEEDBACK_PATH.exists():
        return 1
    with FEEDBACK_PATH.open(encoding="utf-8") as f:
        lines = [ln for ln in f if ln.strip()]
    if not lines:
        return 1
    try:
        return int(json.loads(lines[-1])["id"]) + 1
    except (KeyError, ValueError, json.JSONDecodeError):
        return len(lines) + 1


def save_feedback(
    question: str,
    answer: str,
    vote: str,
    scene: str | None = None,
    comment: str | None = None,
) -> dict:
    """记录一条点赞/点踩反馈，返回写入的记录（含自增 id）。"""
    if vote not in VALID_VOTES:
        raise ValueError("vote 只能是 up 或 down")
    question = (question or "").strip()
    answer = (answer or "").strip()
    if not question or not answer:
        raise ValueError("question 与 answer 不能为空")

    rec = {
        "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "vote": vote,
        "vote_cn": _VOTE_CN[vote],
        "scene": scene or "",
        "question": question[:500],
        "answer": answer[:2000],
        "comment": (comment or "")[:500],
    }
    FEEDBACK_PATH.parent.mkdir(parents=True, exist_ok=True)
    with _LOCK:
        rec = {"id": _next_id(), **rec}
        with FEEDBACK_PATH.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return rec


def list_feedback(limit: int = 100) -> list[dict]:
    """最近的反馈，按时间倒序；limit <= 0 返回全部。"""
    if not FEEDBACK_PATH.exists():
        return []
    with FEEDBACK_PATH.open(encoding="utf-8") as f:
        rows = [json.loads(ln) for ln in f if ln.strip()]
    if limit and limit > 0:
        rows = rows[-limit:]
    return rows[::-1]


def feedback_stats() -> dict:
    """反馈总数与点赞/点踩计数。"""
    rows = list_feedback(limit=0)
    up = sum(1 for r in rows if r.get("vote") == "up")
    down = sum(1 for r in rows if r.get("vote") == "down")
    return {"total": len(rows), "up": up, "down": down}