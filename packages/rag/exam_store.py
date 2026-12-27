"""考试时段配置的持久化存储（data/exam_windows.json）。

- 导师端在界面上设置/清除考试时段，接口写入本文件；后端与 Gradio 进程都从文件读取，重启不丢。
- 时间用不带时区的本地时间 ISO 字符串（如 2026-12-28T09:00:00）。
- 文件不存在或为空时表示未设置考试时段，问答正常开放。
"""
import json
import os
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PATH = ROOT / "data" / "exam_windows.json"


def config_path() -> Path:
    """允许用 EXAM_CONFIG_PATH 环境变量覆盖路径（测试隔离用）。"""
    override = os.environ.get("EXAM_CONFIG_PATH")
    return Path(override) if override else DEFAULT_PATH


def to_naive(dt: datetime) -> datetime:
    """统一为本地 naive datetime，避免 aware/naive 比较报错。"""
    if dt.tzinfo is not None:
        return dt.astimezone().replace(tzinfo=None)
    return dt


def _iso(dt: datetime) -> str:
    return to_naive(dt).isoformat(timespec="seconds")


def load_windows() -> list[tuple[datetime, datetime]]:
    """读取配置，返回 [(start, end)]；非法条目跳过。"""
    path = config_path()
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        rows = data.get("windows", []) if isinstance(data, dict) else data
    except (OSError, ValueError):
        return []
    windows: list[tuple[datetime, datetime]] = []
    for row in rows or []:
        try:
            start = to_naive(datetime.fromisoformat(str(row["start"])))
            end = to_naive(datetime.fromisoformat(str(row["end"])))
        except (KeyError, TypeError, ValueError):
            continue
        if start < end:
            windows.append((start, end))
    return windows


def save_windows(windows: list[tuple[datetime, datetime]]) -> list[dict]:
    """校验并保存考试时段，返回规范化后的 [{start, end}]。"""
    normalized: list[dict] = []
    for start, end in windows:
        s = to_naive(start)
        e = to_naive(end)
        if s >= e:
            raise ValueError("考试时段的开始时间必须早于结束时间")
        normalized.append({"start": _iso(s), "end": _iso(e)})
    path = config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps({"windows": normalized}, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)
    return normalized


def active_now(now: datetime | None = None) -> bool:
    """当前时间是否落在任一考试时段内。"""
    current = to_naive(now or datetime.now())
    return any(start <= current <= end for start, end in load_windows())
