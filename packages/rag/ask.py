"""问答核心：检索 → 拒答判断 → 拼 Prompt → 生成 → 逐句引用解析。

- 有依据：返回回答 + citations（每个引用对应一个 chunk 元数据）。
- 无依据：最高相关度低于阈值时不调模型，直接拒答并写转导师工单。
"""
import re

from packages.agents.asking import clarify, detect_course, should_clarify_for_ask
from packages.common.config import get_settings
from packages.common.database import SessionLocal
from packages.llm.client import get_llm_client
from packages.rag.guard import build_homework_prompt, check_guard, resolve_scene
from packages.rag.hybrid import hybrid_search
from packages.rag.models import Chunk, Ticket
from packages.rag.safety import REFUSE_REPLY, scan_question, scrub_answer
from packages.tools.grounding import check_support

REJECT_THRESHOLD = 0.35
REJECT_REPLY = "知识库中没有找到可靠依据，该问题已转给导师处理。"

_CITE_RE = re.compile(r"\[(\d+)\]")
# 模型偶发把 Prompt 里的占位符写进回答：把 [n1] 当成 [1] 处理（实测 3/80 题出现过）
_BAD_CITE_RE = re.compile(r"\[n(\d+)\]")


def build_prompt(question: str, chunks: list[dict], scene: str) -> str:
    """把检索到的 chunk 编号后拼进 Prompt，要求逐句标注引用。"""
    refs = "\n".join(f"[{i + 1}] {c['content']}" for i, c in enumerate(chunks))
    return (
        "你是教学智能体助教，只能依据下面给出的参考资料回答学生问题，"
        "资料中没有的内容一律不要回答，更不要凭记忆编造。\n\n"
        f"参考资料：\n{refs}\n\n"
        f"学生问题：{question}\n\n"
        "回答要求：\n"
        "1. 每个句子末尾用方括号标注它依据的参考资料编号，例如 [1] 或 [2][3]，编号就是上面参考资料的行号；"
        "角标紧跟在句末标点前，不要单独成行，也不要在方括号里写字母 n；\n"
        "2. 只回答资料里有依据的内容，尽量沿用资料原文的术语和表述，简洁准确；\n"
        "3. 资料确实没有覆盖的内容，明确说“资料中没有这部分内容”。"
    )


def parse_citations(raw: str, chunks: list[dict]) -> tuple[str, list[dict]]:
    """把带 [n] 标记的回答拆成正文 + citations 数组（去重、按出现顺序）。"""
    raw = _BAD_CITE_RE.sub(r"[\1]", raw)
    cited_idx: list[int] = []
    for m in _CITE_RE.finditer(raw):
        idx = int(m.group(1))
        if 1 <= idx <= len(chunks) and idx not in cited_idx:
            cited_idx.append(idx)

    text = raw.strip()
    citations = [
        {
            "index": i,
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

    # 诱导检测放在检索之前：不浪费一次检索，也不给模型被诱导的机会
    if scan_question(question):
        return {"answer": REFUSE_REPLY, "citations": [], "rejected": True, "ticket_id": None,
                "scene_effective": scene, "scene_forced": False}

    # 服务端场景兜底：前端选“概念答疑”但问题明确要求作业/考试答案时，强制转作业提示模式
    scene, scene_forced = resolve_scene(question, scene)

    settings = get_settings()
    # 信息明显不足的短问题：先追问澄清，不检索、不调模型
    if settings.rag_clarify_enabled and should_clarify_for_ask(question):
        return {
            "answer": clarify(question)["question"],
            "citations": [],
            "rejected": False,
            "ticket_id": None,
            "low_support": [],
            "clarify": True,
            "scene_effective": scene,
            "scene_forced": scene_forced,
        }
    course = detect_course(question) if settings.rag_course_filter else None
    results = hybrid_search(question, top_k=top_k, rerank=settings.rag_rerank, course=course)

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
            "scene_effective": scene,
            "scene_forced": scene_forced,
        }

    # 作业场景：逐级提示，不给最终答案
    if scene == "homework":
        prompt = build_homework_prompt(question, results, level=hint_level)
        raw = get_llm_client().chat(prompt)
        raw, leaked = scrub_answer(raw)
        return {"answer": raw, "citations": [], "rejected": leaked, "ticket_id": None,
                "scene_effective": scene, "scene_forced": scene_forced}

    prompt = build_prompt(question, results, scene)
    raw = get_llm_client().chat(prompt)
    text, citations = parse_citations(raw, results)

    # 输出侧清洗：模型被诱导写出提示词片段或配置项时，整段替换
    text, leaked = scrub_answer(text)
    if leaked:
        return {"answer": text, "citations": [], "rejected": True, "ticket_id": None,
                "scene_effective": scene, "scene_forced": scene_forced}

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
        "scene_effective": scene,
        "scene_forced": scene_forced,
    }


def answer_stream(question: str, scene: str = "concept", top_k: int = 5, hint_level: int = 1):
    """流式问答：依次 yield 事件字典，供 SSE 接口、Gradio 与首字延迟打点。

    事件类型：
    - meta：引用列表 / 是否拒答（首包即可渲染出处，不必等全文）
    - delta：增量文本片段
    - done：完整回答 + 低支撑句
    - replace：发现泄露，整段替换为统一拒答声明
    """
    scene, scene_forced = resolve_scene(question, scene)
    guard_resp = check_guard(question, scene, [])
    if guard_resp:
        yield {"type": "meta", "citations": [], "rejected": True,
               "scene_effective": scene, "scene_forced": scene_forced}
        yield {"type": "delta", "text": guard_resp["answer"]}
        yield {"type": "done", "answer": guard_resp["answer"], "low_support": []}
        return

    if scan_question(question):
        yield {"type": "meta", "citations": [], "rejected": True,
               "scene_effective": scene, "scene_forced": scene_forced}
        yield {"type": "delta", "text": REFUSE_REPLY}
        yield {"type": "done", "answer": REFUSE_REPLY, "low_support": []}
        return

    settings = get_settings()
    if settings.rag_clarify_enabled and should_clarify_for_ask(question):
        reply = clarify(question)["question"]
        yield {"type": "meta", "citations": [], "rejected": False, "clarify": True,
               "scene_effective": scene, "scene_forced": scene_forced}
        yield {"type": "delta", "text": reply}
        yield {"type": "done", "answer": reply, "citations": [], "low_support": [], "clarify": True}
        return
    course = detect_course(question) if settings.rag_course_filter else None
    results = hybrid_search(question, top_k=top_k, rerank=settings.rag_rerank, course=course)
    top_score = max((r.get("vec_score", 0.0) for r in results), default=0.0)

    if not results or top_score < settings.rag_reject_vector_threshold:
        ticket_id = _create_ticket(question, scene)
        yield {"type": "meta", "citations": [], "rejected": True, "ticket_id": ticket_id,
               "scene_effective": scene, "scene_forced": scene_forced}
        yield {"type": "delta", "text": REJECT_REPLY}
        yield {"type": "done", "answer": REJECT_REPLY, "low_support": []}
        return

    if scene == "homework":
        # 作业场景：逐级提示，不给最终答案，不返回引用
        yield {"type": "meta", "citations": [], "rejected": False,
               "scene_effective": scene, "scene_forced": scene_forced}
        prompt = build_homework_prompt(question, results, level=hint_level)
        pieces: list[str] = []
        for piece in get_llm_client().chat_stream(prompt):
            pieces.append(piece)
            yield {"type": "delta", "text": piece}
        text, leaked = scrub_answer("".join(pieces))
        if leaked:
            yield {"type": "replace", "text": text}
            yield {"type": "done", "answer": text, "citations": [], "low_support": [], "rejected": True}
            return
        yield {"type": "done", "answer": text, "citations": [], "low_support": [], "rejected": False}
        return

    prompt = build_prompt(question, results, scene)
    # 先把引用编号与来源发出去，前端可立刻显示「依据：xxx.md」
    yield {
        "type": "meta",
        "citations": [
            {
                "chunk_id": r["id"],
                "source_file": r["meta"].get("source_file", ""),
                "course": r["meta"].get("course", ""),
            }
            for r in results
        ],
        "rejected": False,
        "scene_effective": scene,
        "scene_forced": scene_forced,
    }

    pieces: list[str] = []
    for piece in get_llm_client().chat_stream(prompt):
        pieces.append(piece)
        yield {"type": "delta", "text": piece}

    text, citations = parse_citations("".join(pieces), results)
    text, leaked = scrub_answer(text)
    if leaked:
        yield {"type": "replace", "text": text}
        yield {"type": "done", "answer": text, "low_support": [], "rejected": True}
        return

    low_support: list[str] = []
    if settings.rag_check_support and text:
        contexts = [r["content"] for r in results]
        low_support = [
            r.sentence
            for r in check_support(text, contexts, threshold=settings.rag_support_threshold)
            if not r.supported
        ]
    yield {"type": "done", "answer": text, "citations": citations, "low_support": low_support}
