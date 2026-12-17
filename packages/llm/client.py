"""统一 LLM 抽象层。

- 所有对大模型的调用只走本模块，业务代码不直接 import openai。
- base_url / 模型名 / Key 全部来自 `.env`，切换官方 DashScope、第三方中转或本地
  Qwen（Ollama 等 OpenAI 兼容服务）只改配置，不动这里的调用逻辑。
- 本地不跑 7B 大模型；4GB 显存只跑嵌入与重排小模型，大模型走云端 API。
- 每次调用的 token 用量写进 `packages.llm.usage` 账本，供成本统计与界面展示。
"""
from functools import lru_cache

from openai import OpenAI

from packages.common.config import get_settings
from packages.llm.usage import get_ledger


class LLMClient:
    """OpenAI 兼容客户端封装（通义千问 / 中转 / 本地 Qwen 均可对接）。"""

    def __init__(self) -> None:
        settings = get_settings()
        self.model = settings.llm_model
        self._extra_body = {"enable_thinking": False} if settings.llm_disable_thinking else None
        self._client = OpenAI(
            api_key=settings.dashscope_api_key,
            base_url=settings.llm_base_url,
        )

    def _extra(self) -> dict:
        """关闭思考模式的请求参数（不需要时返回空字典，不向接口传多余字段）。"""
        return {"extra_body": self._extra_body} if self._extra_body else {}

    def chat(self, prompt: str, temperature: float = 0.1) -> str:
        """单轮问答，返回模型文本。"""
        resp = self._client.chat.completions.create(
            model=self.model,
            messages=[{"role": "user", "content": prompt}],
            temperature=temperature,
            **self._extra(),
        )
        usage = getattr(resp, "usage", None)
        if usage is not None:
            get_ledger().add(self.model, usage.prompt_tokens, usage.completion_tokens)
        return resp.choices[0].message.content or ""

    def chat_stream(self, prompt: str, temperature: float = 0.1):
        """流式单轮问答：逐段 yield 增量文本，用于首字延迟打点与前端打字机效果。"""
        kwargs = dict(
            model=self.model,
            messages=[{"role": "user", "content": prompt}],
            temperature=temperature,
            stream=True,
            **self._extra(),
        )
        try:
            stream = self._client.chat.completions.create(
                stream_options={"include_usage": True}, **kwargs
            )
        except Exception:  # 个别中转/本地服务不认 stream_options，退回不带该参数
            stream = self._client.chat.completions.create(**kwargs)
        usage_recorded = False
        for chunk in stream:
            usage = getattr(chunk, "usage", None)
            if usage is not None and not usage_recorded:
                get_ledger().add(self.model, usage.prompt_tokens, usage.completion_tokens)
                usage_recorded = True
            if not chunk.choices:
                continue
            piece = chunk.choices[0].delta.content
            if piece:
                yield piece


@lru_cache
def get_llm_client() -> LLMClient:
    """LLM 客户端单例。"""
    return LLMClient()