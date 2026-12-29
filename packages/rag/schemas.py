"""工单接口的请求体 / 响应体模型。"""
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class TicketCreate(BaseModel):
    """学生提交问题、生成工单。"""

    question: str = Field(..., min_length=1, description="学生问题")
    scene: str | None = Field(default=None, description="concept 概念答疑 / homework 作业求解")


class TicketAnswer(BaseModel):
    """导师作答请求体。"""

    answer: str = Field(..., min_length=1, description="导师给出的回答")


class TicketOut(BaseModel):
    """工单响应体。"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    question: str
    answer: str | None
    status: str
    scene: str | None
    created_at: datetime


class AskRequest(BaseModel):
    """问答请求体。"""

    question: str = Field(..., min_length=1, description="学生问题")
    scene: str = Field(default="concept", description="concept 概念答疑 / homework 作业求解")
    hint_level: int = Field(default=1, ge=1, le=3, description="作业场景提示等级 1-3")


class Citation(BaseModel):
    """单条引用：指向一个知识库 chunk。"""

    chunk_id: int
    source_file: str
    course: str
    content: str


class AskResponse(BaseModel):
    """问答响应体。"""

    answer: str
    citations: list[Citation]
    rejected: bool
    ticket_id: int | None = None
    low_support: list[str] = Field(default_factory=list, description="低支撑句子，界面可标黄提示")
    clarify: bool = Field(default=False, description="是否为信息不足时的澄清追问")
    scene_effective: str = Field(default="concept", description="实际生效场景：concept 或 homework")
    scene_forced: bool = Field(
        default=False,
        description="是否由服务端按作业/考试求解意图强制把概念场景改判为 homework",
    )
