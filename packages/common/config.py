"""应用配置：从项目根目录 `.env` 读取 LLM 与数据库参数。

- 真实密钥只在本地 `.env`（已被 .gitignore 忽略），本文件不硬编码任何密钥。
- 切官方 DashScope / 本地 Qwen 只改 `.env`，业务代码不动。
"""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# 项目根目录（packages/common/config.py -> common -> packages -> 根目录）
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # 云端 LLM（OpenAI 兼容接口）。以下字段给默认值，保证没有 .env 时也能导入应用与收集测试；
    # 真正调用模型前必须在 .env 里填自己的地址、模型名与 Key。
    llm_base_url: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"
    llm_model: str = "qwen-turbo"
    dashscope_api_key: str = ""

    # PostgreSQL 16 + pgvector。默认值与 docker-compose.yml 的 db 服务一致；用本机 PostgreSQL 时在 .env 覆盖
    db_host: str = "127.0.0.1"
    db_port: int = 5432
    db_name: str = "edu_rag"
    db_user: str = "postgres"
    db_password: str = "postgres"

    # 导师端管理接口令牌：留空表示不校验（单机演示默认）；在 .env 设置后，写操作需带请求头 X-Mentor-Token
    mentor_token: str = ""

    # 检索参数（可用 .env 覆盖，不用改代码）
    rag_rerank: bool = False              # 是否启用重排：实测精排不涨精度、单题 +6.5s（CPU），默认关闭，需要时打开
    rag_rerank_candidates: int = 20      # 送进重排的候选数，越大越慢
    # 拒答阈值：开启重排时看重排分数（0~1），关闭重排时看向量余弦相似度，两者量级不同不能混用
    rag_reject_threshold: float = 0.35
    rag_reject_vector_threshold: float = 0.57
    # 落地性检查：逐句与资料做余弦比对，低于阈值的句子标为「低支撑」
    rag_check_support: bool = True
    rag_support_threshold: float = 0.65
    rag_course_filter: bool = True       # 识别出课程时只在本课程内检索，防跨课程同名词误召回
    rag_clarify_enabled: bool = True     # 明显信息不足的短问题先追问澄清（不检索、不调模型）
    # 思考型模型（如 deepseek-v4.1-flash）会先吐一段 reasoning_content，实测把首字延迟从 ~3s 拉到 4~38s。
    # 打开此开关时传 enable_thinking=False 关闭思考；换成不支持该参数的服务（如本地 Ollama）时置为 false。
    llm_disable_thinking: bool = True
    # 成本折算单价（元 / 百万 token），按所用服务的账单口径填；留 0 表示只统计 token 不折算金额
    llm_price_in_per_m: float = 0.0
    llm_price_out_per_m: float = 0.0

    @property
    def database_url(self) -> str:
        """SQLAlchemy 连接串（psycopg2 驱动）。"""
        return (
            f"postgresql+psycopg2://{self.db_user}:{self.db_password}"
            f"@{self.db_host}:{self.db_port}/{self.db_name}"
        )


@lru_cache
def get_settings() -> Settings:
    """配置单例，避免重复读 .env。"""
    return Settings()
