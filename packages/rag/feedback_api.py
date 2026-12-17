"""学生端反馈接口：POST /feedback 记录点赞/点踩，GET /feedback 查看统计与最近记录。"""
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from packages.rag.feedback import feedback_stats, list_feedback, save_feedback

router = APIRouter(prefix="/feedback", tags=["feedback"])


class FeedbackRequest(BaseModel):
    """学生端对一次回答的反馈。"""

    question: str = Field(..., min_length=1, description="学生问题")
    answer: str = Field(..., min_length=1, description="系统回答正文")
    vote: str = Field(..., description="up 有帮助 / down 没帮助")
    scene: str | None = Field(default=None, description="concept 概念答疑 / homework 作业求解")
    comment: str | None = Field(default=None, description="可选文字说明")


@router.post("", status_code=201)
def create_feedback(payload: FeedbackRequest):
    """记录一条点赞/点踩。"""
    try:
        return save_feedback(payload.question, payload.answer, payload.vote, payload.scene, payload.comment)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("")
def get_feedback(limit: int = Query(default=50, ge=1, le=500, description="返回最近多少条")):
    """返回反馈统计（总数、点赞、点踩）与最近记录。"""
    return {"stats": feedback_stats(), "items": list_feedback(limit=limit)}