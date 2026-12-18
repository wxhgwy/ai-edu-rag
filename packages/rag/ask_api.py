"""学生端问答接口：POST /ask → 检索 + 生成 + 引用（或拒答转工单）。

POST /ask/stream 为同一条链路的 SSE 版本，首包先给引用，再逐字推正文。
"""
import json

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from packages.rag.ask import answer, answer_stream
from packages.rag.schemas import AskRequest, AskResponse

router = APIRouter(prefix="/ask", tags=["ask"])


@router.post("", response_model=AskResponse)
def ask(payload: AskRequest):
    """学生提问，返回带逐句引用的回答；无依据时拒答并转工单。"""
    return answer(payload.question, scene=payload.scene, hint_level=payload.hint_level)


@router.post("/stream")
def ask_stream(payload: AskRequest):
    """流式问答（SSE）：每个事件一行 `data: {json}`，type 为 meta / delta / done / replace。"""

    def gen():
        for event in answer_stream(payload.question, scene=payload.scene, hint_level=payload.hint_level):
            yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"

    return StreamingResponse(gen(), media_type="text/event-stream")
