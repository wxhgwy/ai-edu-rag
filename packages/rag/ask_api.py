"""学生端问答接口：POST /ask → 检索 + 生成 + 引用（或拒答转工单）。"""
from fastapi import APIRouter

from packages.rag.ask import answer
from packages.rag.schemas import AskRequest, AskResponse

router = APIRouter(prefix="/ask", tags=["ask"])


@router.post("", response_model=AskResponse)
def ask(payload: AskRequest):
    """学生提问，返回带逐句引用的回答；无依据时拒答并转工单。"""
    return answer(payload.question, scene=payload.scene, hint_level=payload.hint_level)
