"""追问接入测试：短且信息不足的问题先澄清，且不影响 200 条评测集。"""
import json
from pathlib import Path

import packages.rag.ask as ask_mod
from packages.agents.asking import should_clarify_for_ask

EVAL_PATH = Path(__file__).resolve().parent.parent / "eval" / "eval_200.json"


def test_eval_questions_never_trigger_clarify():
    items = json.loads(EVAL_PATH.read_text(encoding="utf-8"))
    assert all(not should_clarify_for_ask(q["question"]) for q in items)


def test_short_vague_question_clarifies():
    assert should_clarify_for_ask("时间复杂度") is True
    assert should_clarify_for_ask("帮我看看") is True
    assert should_clarify_for_ask("这个报错怎么办") is True
    assert should_clarify_for_ask("什么是TCP？") is False


def test_answer_returns_clarify_without_retrieval(monkeypatch):
    def _boom(*a, **k):
        raise AssertionError("信息不足的问题不应触发检索")

    monkeypatch.setattr(ask_mod, "hybrid_search", _boom)
    r = ask_mod.answer("时间复杂度")
    assert r["clarify"] is True
    assert r["rejected"] is False
    assert r["citations"] == []
    assert "定义与原理" in r["answer"]


def test_answer_stream_emits_clarify_events(monkeypatch):
    monkeypatch.setattr(ask_mod, "hybrid_search", lambda *a, **k: (_ for _ in ()).throw(AssertionError("不应检索")))
    events = list(ask_mod.answer_stream("这个报错怎么办"))
    assert events[0]["type"] == "meta" and events[0].get("clarify") is True
    assert events[-1]["type"] == "done" and events[-1].get("clarify") is True
    assert "哪门课" in events[-1]["answer"]
