"""ORM 模型：转导师工单表 + 知识库分块表。"""
from datetime import datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import BigInteger, DateTime, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from packages.common.database import Base


class Ticket(Base):
    """转导师工单：学生提出、知识库无法直接作答或需导师介入的问题。"""

    __tablename__ = "tickets"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    question: Mapped[str] = mapped_column(Text, nullable=False, comment="学生问题")
    answer: Mapped[str | None] = mapped_column(Text, nullable=True, comment="导师作答，未答为空")
    # pending 待作答 / answered 已作答 / closed 已关闭
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    # concept 概念答疑 / homework 作业求解（教学护栏分流标记）
    scene: Mapped[str | None] = mapped_column(String(20), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )


class Chunk(Base):
    """知识库分块：一段文本 + 元数据 + 1024 维向量。

    对应任务书 chunks(id, content, meta jsonb, embedding vector(1024))。
    向量列允许为空，先入库正文、再批量补向量，入库与向量化解耦。
    """

    __tablename__ = "chunks"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    content: Mapped[str] = mapped_column(Text, nullable=False, comment="切分后的正文")
    # 来源文件 / 页码 / 课程 / 知识点 / 版本 / 文件哈希 等
    meta: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict, comment="元数据")
    embedding: Mapped[list | None] = mapped_column(Vector(1024), nullable=True, comment="bge-m3 向量")
