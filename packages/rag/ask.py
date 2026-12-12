"""问答核心：检索 → 拒答判断 → 拼 Prompt → 生成 → 逐句引用解析。

- 有依据：返回回答 + citations（每个引用对应一个 chunk 元数据）。
- 无依据：最高相关度低于阈值时不调模型，直接拒答并写转导师工单。
"""
import re

from packages.common.config import get_settings
from packages.common.database import SessionLocal
from packages.llm.client import get_llm_client
from packages.rag.guard import build_homework_prompt, check_guard
from packages.rag.hybrid import hybrid_search
from packages.rag.models import Chunk, Ticket
from packages.tools.grounding import check_support

REJECT_THRESHOLD = 0.35
REJECT_REPLY = "知识库中没有找到可靠依据，该问题已转给导师处理。"

_CITE_RE = re.compile(r"\[(\d+)\]")


def build_prompt(question: str, chunks: list[dict], scene: str) -> str:
    """把检索到的 chunk 编号后拼进 Prompt，要求逐句标注引用。"""
    refs = "\n".join(f"[{i + 1}] {c['content']}" for i, c in enumerate(chunks))
    return (
        "你是教学智能体助教，只能依据下面给出的参考资料回答学生问题，"
        "资料中没有的内容一律不要回答，更不要凭记忆编造。\n\n"
        f"参考资料：\n{refs}\n\n"
        f"学生问题：{question}\n\n"
        "回答要求：\n"
        "1. 每个句子末尾用 [n] 标注它依据的参考编号（n 是上面参考资料的行号）；\n"
        "2. 只回答资料里有依据的内容，简洁准确；\n"
        "3. 资料确实没有覆盖的内容，明确说“资料中没有这部分内容”。"
    )


def parse_citations(raw: str, chunks: list[dict]) -> tuple[str, list[dict]]:
    """把带 [n] 标记的回答拆成正文 + citations 数组（去重、按出现顺序）。"""
    cited_idx: list[int] = []
    for m in _CITE_RE.finditer(raw):
        idx = int(m.group(1))
        if 1 <= idx <= len(chunks) and idx not in cited_idx:
            cited_idx.append(idx)

    text = raw.strip()
    citations = [
        {
            "chunk_id": chunks[i - 1]["id"],
            "source_file": chunks[i - 1]["meta"].get("source_file", ""),
            "course": chunks[i - 1]["meta"].get("course", ""),
            "content": chunks[i - 1]["content"],
        }
        for i in cited_idx
    ]
    return text, citations


def _create_ticket(question: str, scene: str | None) -> int:
    with SessionLocal() as db:
        ticket = Ticket(question=question, scene=scene, status="pending")
        db.add(ticket)
        db.commit()
        db.refresh(ticket)
        return ticket.id


def answer(question: str, scene: str = "concept", top_k: int = 5, hint_level: int = 1) -> dict:
    """端到端问答。返回 {answer, citations, rejected, ticket_id}。

    - 考试期间：直接关闭问答。
    - 作业场景：逐级提示，不给最终答案。
    - 无依据：拒答并转工单。
    """
    guard_resp = check_guard(question, scene, [])
    if guard_resp:
        return guard_resp

    settings = get_settings()
    results = hybrid_search(question, top_k=top_k, rerank=settings.rag_rerank)

    # 拒答只看向量余弦，与是否重排解耦：重排分数随模型/候选数漂移，实测 100% 定准的是余弦
    top_score = max((r.get("vec_score", 0.0) for r in results), default=0.0)
    threshold = settings.rag_reject_vector_threshold

    # 拒答：最高相关度低于阈值，或没有任何 chunk
    if not results or top_score < threshold:
        ticket_id = _create_ticket(question, scene)
        return {
            "answer": REJECT_REPLY,
            "citations": [],
            "rejected": True,
            "ticket_id": ticket_id,
        }

    # 作业场景：逐级提示，不给最终答案
    if scene == "homework":
        prompt = build_homework_prompt(question, results, level=hint_level)
        raw = get_llm_client().chat(prompt)
        return {"answer": raw, "citations": [], "rejected": False, "ticket_id": None}

    prompt = build_prompt(question, results, scene)
    raw = get_llm_client().chat(prompt)
    text, citations = parse_citations(raw, results)

    # 落地性检查：标出没有资料依据的句子，交给前端标黄提示
    low_support: list[str] = []
    if settings.rag_check_support and text:
        contexts = [r["content"] for r in results]
        low_support = [
            r.sentence
            for r in check_support(text, contexts, threshold=settings.rag_support_threshold)
            if not r.supported
        ]

    return {
        "answer": text,
        "citations": citations,
        "rejected": False,
        "ticket_id": None,
        "low_support": low_support,
    }
