r"""FastAPI 应用入口（AI_EDU RAG 知识库问答模块）。

启动（项目根目录下）：
    venv\Scripts\python -m uvicorn app.main:app --reload
自动文档：http://127.0.0.1:8000/docs
"""
import logging

from fastapi import Depends, FastAPI
from sqlalchemy import text
from sqlalchemy.orm import Session

from packages.common.config import get_settings
from packages.common.database import get_db
from packages.rag import api, ask_api, feedback_api, guard_api, kb_api

logger = logging.getLogger("ai_edu.app")

app = FastAPI(title="AI_EDU RAG 知识库问答模块")


def _log_mentor_auth_mode() -> None:
    """启动日志提示管理接口的鉴权状态，避免并入主系统时漏配 MENTOR_TOKEN。"""
    if get_settings().mentor_token.strip():
        logger.info("管理接口鉴权：已配置 MENTOR_TOKEN，管理接口需要请求头 X-Mentor-Token。")
    else:
        logger.warning(
            "当前为无鉴权单机演示模式：MENTOR_TOKEN 为空，工单回答/回灌、知识库删除/重建索引、"
            "考试时段设置等管理接口不校验身份；并入 AI_EDU 主系统前必须配置 MENTOR_TOKEN 或替换为主系统鉴权。"
        )


_log_mentor_auth_mode()

app.include_router(api.router)
app.include_router(ask_api.router)
app.include_router(feedback_api.router)
app.include_router(guard_api.router)
app.include_router(kb_api.router)


@app.get("/health", tags=["system"])
def health(db: Session = Depends(get_db)):
    """健康检查：能连上数据库即返回 ok。"""
    db.execute(text("SELECT 1"))
    return {"status": "ok"}
