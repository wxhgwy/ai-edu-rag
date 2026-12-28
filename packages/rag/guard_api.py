"""教学护栏接口：导师端查看/设置/清除考试时段（考试期间对考生关闭问答）。

- GET  /guard/exam        查看当前是否处于考试时段与已配置时段
- PUT  /guard/exam        整体替换考试时段 [{start, end}]
- POST /guard/exam/clear  清除全部考试时段，恢复开放
"""
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from packages.common.auth import require_mentor_token
from packages.rag import exam_store
from packages.rag.guard import is_exam_time, set_exam_windows

router = APIRouter(prefix="/guard", tags=["guard"])


class ExamWindowIn(BaseModel):
    start: datetime = Field(..., description="开始时间（本地时间，ISO 格式）")
    end: datetime = Field(..., description="结束时间（本地时间，ISO 格式）")


class ExamConfigIn(BaseModel):
    windows: list[ExamWindowIn] = Field(default_factory=list, description="考试时段列表，传空表示无考试")


def _snapshot() -> dict:
    wins = exam_store.load_windows()
    return {
        "active": is_exam_time(),
        "now": datetime.now().isoformat(timespec="seconds"),
        "windows": [{"start": s.isoformat(timespec="seconds"), "end": e.isoformat(timespec="seconds")} for s, e in wins],
    }


@router.get("/exam")
def get_exam_config():
    """查询考试时段配置与当前是否关闭。"""
    return _snapshot()


@router.put("/exam", dependencies=[Depends(require_mentor_token)])
def put_exam_config(payload: ExamConfigIn):
    """整体替换考试时段；保存后立即生效（后端与界面进程都读持久化文件）。"""
    windows = [(w.start, w.end) for w in payload.windows]
    try:
        saved = exam_store.save_windows(windows)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    set_exam_windows([(datetime.fromisoformat(w["start"]), datetime.fromisoformat(w["end"])) for w in saved])
    return _snapshot()


@router.post("/exam/clear", dependencies=[Depends(require_mentor_token)])
def clear_exam_config():
    """清除全部考试时段。"""
    exam_store.save_windows([])
    set_exam_windows([])
    return _snapshot()
