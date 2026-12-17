"""Token 用量账本：每次 LLM 调用记录 prompt/completion token，供成本统计与界面展示。

- 数据只在本进程内存里累计，重启清零；不发任何额外请求。
- 单价（元 / 百万 token）来自 `.env` 的 `LLM_PRICE_IN_PER_M` / `LLM_PRICE_OUT_PER_M`，
  未配置时只报 token 量，不编价格。
"""
import threading


class UsageLedger:
    """线程安全的 token 累计器。"""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.calls = 0
        self.prompt_tokens = 0
        self.completion_tokens = 0
        self.records: list[dict] = []

    def add(self, model: str, prompt_tokens: int, completion_tokens: int) -> None:
        with self._lock:
            self.calls += 1
            self.prompt_tokens += int(prompt_tokens or 0)
            self.completion_tokens += int(completion_tokens or 0)
            self.records.append(
                {
                    "model": model,
                    "prompt_tokens": int(prompt_tokens or 0),
                    "completion_tokens": int(completion_tokens or 0),
                }
            )

    def snapshot(self) -> dict:
        """当前累计值快照（拷贝，可安全传给界面或写 JSON）。"""
        with self._lock:
            records = list(self.records)
            calls, p, c = self.calls, self.prompt_tokens, self.completion_tokens
        return {
            "calls": calls,
            "prompt_tokens": p,
            "completion_tokens": c,
            "total_tokens": p + c,
            "avg_prompt_tokens": round(p / calls, 1) if calls else 0.0,
            "avg_completion_tokens": round(c / calls, 1) if calls else 0.0,
            "records": records,
        }

    def reset(self) -> None:
        with self._lock:
            self.calls = 0
            self.prompt_tokens = 0
            self.completion_tokens = 0
            self.records = []


_LEDGER = UsageLedger()


def get_ledger() -> UsageLedger:
    """进程级单例账本。"""
    return _LEDGER


def estimate_cost(prompt_tokens: int, completion_tokens: int, price_in_per_m: float, price_out_per_m: float) -> float:
    """按「元 / 百万 token」折算成本；单价为 0 时返回 0（表示未配置单价）。"""
    return round(prompt_tokens / 1_000_000 * price_in_per_m + completion_tokens / 1_000_000 * price_out_per_m, 6)