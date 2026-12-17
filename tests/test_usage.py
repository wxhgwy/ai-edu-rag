"""Token 账本与客户端用量记录的单测（不联网）。"""
import packages.llm.client as client_mod
from packages.llm.usage import UsageLedger, estimate_cost, get_ledger


def test_ledger_accumulates():
    led = UsageLedger()
    led.add("m", 100, 20)
    led.add("m", 50, 10)
    snap = led.snapshot()
    assert snap["calls"] == 2
    assert snap["prompt_tokens"] == 150
    assert snap["completion_tokens"] == 30
    assert snap["total_tokens"] == 180
    assert snap["avg_prompt_tokens"] == 75.0
    assert snap["avg_completion_tokens"] == 15.0


def test_ledger_reset():
    led = UsageLedger()
    led.add("m", 10, 5)
    led.reset()
    snap = led.snapshot()
    assert snap["calls"] == 0 and snap["total_tokens"] == 0 and snap["records"] == []
    assert snap["avg_prompt_tokens"] == 0.0


def test_estimate_cost():
    assert estimate_cost(1_000_000, 1_000_000, 2, 8) == 10.0
    assert estimate_cost(1000, 1000, 0, 0) == 0


class _FakeResp:
    class _U:
        prompt_tokens = 120
        completion_tokens = 30

    usage = _U()

    class _C:
        message = type("M", (), {"content": "hi"})()

    choices = [_C()]


def test_chat_records_usage(monkeypatch):
    class FakeOpenAI:
        def __init__(self, **kw):
            outer = self

            class Completions:
                def create(self, **kw):
                    return _FakeResp()

            self.chat = type("Chat", (), {"completions": Completions()})()

    monkeypatch.setattr(client_mod, "OpenAI", FakeOpenAI)
    get_ledger().reset()
    c = client_mod.LLMClient()
    assert c.chat("hi") == "hi"
    snap = get_ledger().snapshot()
    assert snap["calls"] == 1
    assert snap["prompt_tokens"] == 120
    assert snap["completion_tokens"] == 30
    get_ledger().reset()


def test_chat_stream_records_usage(monkeypatch):
    class Chunk:
        def __init__(self, piece=None, usage=None, choices_n=1):
            self.usage = usage
            self.choices = []
            if choices_n:
                delta = type("D", (), {"content": piece})()
                self.choices = [type("C", (), {"delta": delta})()]

    class Completions:
        def create(self, **kw):
            u = type("U", (), {"prompt_tokens": 200, "completion_tokens": 8})()
            return iter([Chunk("a"), Chunk("b"), Chunk(usage=u, choices_n=0)])

    class FakeOpenAI:
        def __init__(self, **kw):
            self.chat = type("Chat", (), {"completions": Completions()})()

    monkeypatch.setattr(client_mod, "OpenAI", FakeOpenAI)
    get_ledger().reset()
    c = client_mod.LLMClient()
    assert "".join(c.chat_stream("hi")) == "ab"
    snap = get_ledger().snapshot()
    assert snap["calls"] == 1 and snap["prompt_tokens"] == 200 and snap["completion_tokens"] == 8
    get_ledger().reset()