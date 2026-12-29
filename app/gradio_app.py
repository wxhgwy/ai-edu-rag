"""Gradio 界面：学生端问答 + 导师端工单处理 + 知识库管理。

启动（项目根目录下）：
    venv\\Scripts\\python -m app.gradio_app
默认地址：http://127.0.0.1:7860

- 学生端：选场景（概念答疑 / 作业求解）→ 流式显示回答 → 右侧显示引用出处、状态提示、本会话 token 用量；
  回答下方可点赞/点踩，记录写入 data/feedback.jsonl。
- 导师端：查看工单队列（可按状态过滤）→ 选中工单 → 填写回答 → 提交 → 一键回灌知识库。
- 知识库管理：查看文档清单与统计、按文档删除、重建 BM25 索引，以及查看学生反馈。
- 界面只做展示与转发，检索、护栏、拒答、回灌全部复用 packages.rag 里已有的函数。
"""
import html
import os
from datetime import datetime, timedelta

import gradio as gr
import pandas as pd
from sqlalchemy import select

from packages.common.config import get_settings
from packages.common.database import SessionLocal
from packages.llm.usage import estimate_cost, get_ledger
from packages.rag.ask import answer_stream
from packages.rag.backfill import backfill_ticket
from packages.rag.exam_store import load_windows, save_windows
from packages.rag.feedback import feedback_stats, list_feedback, save_feedback
from packages.rag.guard import is_exam_time, set_exam_windows
from packages.rag.kb_admin import delete_document, kb_stats, list_documents, rebuild_index
from packages.rag.models import Ticket

SCENE_LABEL = {"概念答疑": "concept", "作业求解": "homework"}
TICKET_COLUMNS = ["ID", "状态", "场景", "创建时间", "问题", "回答（前 40 字）"]
KB_COLUMNS = ["课程", "来源文件", "文本块数", "哈希（前 12 位）", "文档版本"]
FB_COLUMNS = ["时间", "评价", "场景", "问题", "回答（前 40 字）"]
# 引用跳转页由 FastAPI 提供（uvicorn 默认 8000 端口）；可用环境变量覆盖
API_BASE_URL = os.getenv("AI_EDU_API_BASE", "http://127.0.0.1:8000").rstrip("/")


def _usage_md() -> str:
    """本会话 token 用量与折算费用（单价未配置时只说 token）。"""
    s = get_settings()
    snap = get_ledger().snapshot()
    if s.llm_price_in_per_m or s.llm_price_out_per_m:
        cost = estimate_cost(snap["prompt_tokens"], snap["completion_tokens"], s.llm_price_in_per_m, s.llm_price_out_per_m)
        fee = f"约 {cost:.4f} 元（输入 {s.llm_price_in_per_m:g} / 输出 {s.llm_price_out_per_m:g} 元每百万 token）"
    else:
        fee = "未配置单价（在 .env 填 LLM_PRICE_IN_PER_M / LLM_PRICE_OUT_PER_M 后自动折算）"
    return (
        f"**本会话用量**：LLM 调用 {snap['calls']} 次｜输入 {snap['prompt_tokens']} tokens｜"
        f"输出 {snap['completion_tokens']} tokens｜{fee}"
    )


def _fmt_refs(citations: list[dict]) -> str:
    """把引用列表渲染为可点击的 HTML：点击编号进入原文定位页并高亮对应文本块。"""
    if not citations:
        return '<div style="color:#888;font-size:13px;">无引用</div>'
    items = []
    for c in citations:
        idx = html.escape(str(c.get("index", "")))
        src = html.escape(str(c.get("source_file", "")))
        course = html.escape(str(c.get("course", "")))
        snippet = html.escape(" ".join((c.get("content") or "").split()))
        if len(snippet) > 160:
            snippet = snippet[:160] + "…"
        chunk_id = c.get("chunk_id")
        if chunk_id is not None:
            href = f"{API_BASE_URL}/kb/source?chunk_id={int(chunk_id)}#hit"
            title = (
                f'<a href="{html.escape(href, quote=True)}" target="_blank" rel="noopener" '
                f'title="点击查看原文并定位到该引用文本块" '
                f'style="color:#155eef;text-decoration:none;font-weight:600;">[{idx}] {src}</a>'
            )
        else:
            title = f'<strong>[{idx}] {src}</strong>'
        block = [f'<div style="margin:6px 0 10px;line-height:1.6;">{title}（{course}）']
        if snippet:
            block.append(
                f'<div style="margin:3px 0 0;padding:4px 8px;border-left:3px solid #c9d3e0;'
                f'color:#555;font-size:13px;">{snippet}</div>'
            )
        block.append("</div>")
        items.append("".join(block))
    header = (
        '<div style="font-size:13px;color:#666;margin-bottom:4px;">'
        '引用出处（点击编号查看原文并高亮对应文本块）</div>'
    )
    return header + "".join(items)


def ask_ui(question: str, scene_label: str, hint_level: int):
    """学生端流式问答生成器：依次产出 (回答, 引用, 状态, 用量)。"""
    question = (question or "").strip()
    if not question:
        yield "请输入你的问题。", "", "", _usage_md()
        return

    scene = SCENE_LABEL.get(scene_label, "concept")
    text, refs_md, status_md = "", "", ""
    low_support: list[str] = []
    for ev in answer_stream(question, scene=scene, hint_level=int(hint_level or 1)):
        kind = ev.get("type")
        if kind == "meta":
            forced_notice = (
                "🛡️ 检测到作业/考试求解请求，已自动按「作业求解」模式逐级提示，不直接给答案。"
                if ev.get("scene_forced")
                else ""
            )
            if ev.get("rejected"):
                if ev.get("ticket_id"):
                    status_md = f"⚠️ 知识库中没有可靠依据，已自动转为导师工单 **#{ev['ticket_id']}**。"
                    if forced_notice:
                        status_md = f"{status_md}\n\n{forced_notice}"
                else:
                    status_md = "⚠️ 该问题已被护栏拦截（考试期间关闭 / 诱导请求 / 越界）。"
            elif ev.get("clarify"):
                status_md = "ℹ️ 问题信息不足，先向你确认一下。"
            else:
                if forced_notice:
                    status_md = forced_notice
                cites = [{**c, "index": i + 1} for i, c in enumerate(ev.get("citations") or [])]
                refs_md = _fmt_refs(cites)
        elif kind == "delta":
            text += ev.get("text", "")
        elif kind == "replace":
            text = ev.get("text", "")
            status_md = "⚠️ 回答触发输出侧清洗，已整段替换为统一说明。"
        elif kind == "done":
            low_support = ev.get("low_support") or []
            if ev.get("citations"):
                refs_md = _fmt_refs(ev["citations"])
        yield text, refs_md, status_md, _usage_md()

    if low_support:
        picked = "；".join(f"「{s.strip()}」" for s in low_support[:3])
        extra = f"🔎 以下句子在资料中支撑度偏低，请自行判断：{picked}"
        status_md = f"{status_md}\n\n{extra}" if status_md else extra
    yield text, refs_md, status_md, _usage_md()


# ---------------------- 学生端反馈 ----------------------
def _save_feedback_ui(question: str, answer_text: str, scene_label: str, vote: str) -> str:
    if not (answer_text or "").strip():
        return "还没有可评价的回答。"
    if not (question or "").strip():
        return "缺少问题内容，无法记录反馈。"
    rec = save_feedback(question, answer_text, vote, scene=SCENE_LABEL.get(scene_label, "concept"))
    label = "👍 有帮助" if vote == "up" else "👎 没帮助"
    return f"已记录反馈（{label}，编号 #{rec['id']}）。"


def feedback_up(question: str, answer_text: str, scene_label: str) -> str:
    """学生点击「👍 有帮助」。"""
    return _save_feedback_ui(question, answer_text, scene_label, "up")


def feedback_down(question: str, answer_text: str, scene_label: str) -> str:
    """学生点击「👎 没帮助」。"""
    return _save_feedback_ui(question, answer_text, scene_label, "down")


# ---------------------- 导师端 ----------------------
def _ticket_rows(status_filter: str) -> list[list]:
    with SessionLocal() as db:
        stmt = select(Ticket).order_by(Ticket.created_at.desc(), Ticket.id.desc()).limit(100)
        if status_filter and status_filter != "全部":
            stmt = select(Ticket).where(Ticket.status == status_filter).order_by(Ticket.created_at.desc(), Ticket.id.desc()).limit(100)
        tickets = db.scalars(stmt).all()
        return [
            [
                t.id,
                t.status,
                t.scene or "",
                t.created_at.strftime("%m-%d %H:%M") if t.created_at else "",
                t.question,
                (t.answer or "").replace("\n", " ")[:40],
            ]
            for t in tickets
        ]


def refresh_tickets(status_filter: str):
    rows = _ticket_rows(status_filter)
    choices = [f"{r[0]}｜{r[1]}｜{r[4][:30]}" for r in rows]
    return (
        gr.update(choices=choices, value=None),
        pd.DataFrame(rows, columns=TICKET_COLUMNS),
        "请选择一条工单。",
    )


def show_ticket(choice: str | None) -> str:
    if not choice:
        return "请选择一条工单。"
    tid = int(choice.split("｜")[0])
    with SessionLocal() as db:
        t = db.get(Ticket, tid)
        if t is None:
            return "工单不存在。"
        ans = t.answer or "（尚未作答）"
        return f"**工单 #{t.id}**（{t.status}）\n\n**问题**：{t.question}\n\n**回答**：{ans}"


def submit_answer(choice: str | None, answer_text: str) -> str:
    if not choice:
        return "请先选择工单。"
    answer_text = (answer_text or "").strip()
    if not answer_text:
        return "回答不能为空。"
    tid = int(choice.split("｜")[0])
    with SessionLocal() as db:
        t = db.get(Ticket, tid)
        if t is None:
            return "工单不存在。"
        t.answer = answer_text
        t.status = "answered"
        db.commit()
    return f"工单 #{tid} 已提交给导师回答，状态置为 answered；可点「回灌知识库」写入知识库。"


def do_backfill(choice: str | None) -> str:
    if not choice:
        return "请先选择工单。"
    tid = int(choice.split("｜")[0])
    try:
        res = backfill_ticket(tid)
        return f"工单 #{tid} 已回灌知识库（新增 {res['chunks_added']} 条 chunk，状态置为 closed）。"
    except ValueError as exc:
        return f"回灌失败：{exc}"


# ---------------------- 考试时段开关（教学护栏） ----------------------
def _parse_local_dt(text: str) -> datetime:
    text = (text or "").strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    return datetime.fromisoformat(text)


def exam_snapshot_md() -> str:
    """显示当前考试开关状态与已配置时段。"""
    wins = load_windows()
    state = "**已关闭问答（考试时段）**" if is_exam_time() else "开放中"
    rows = "；".join(f"{s.strftime('%m-%d %H:%M')} 至 {e.strftime('%m-%d %H:%M')}" for s, e in wins) or "（未设置）"
    return f"当前状态：{state}\n\n考试时段：{rows}"


def set_exam_ui(start_text: str, end_text: str) -> str:
    """导师端设置一个考试时段并持久化，立即生效。"""
    try:
        start, end = _parse_local_dt(start_text), _parse_local_dt(end_text)
        saved = save_windows([(start, end)])
        set_exam_windows([(_parse_local_dt(w["start"]), _parse_local_dt(w["end"])) for w in saved])
    except Exception as exc:  # noqa: BLE001 界面直接提示错误
        return f"设置失败：{exc}"
    return f"已设置考试时段：{saved[0]['start']} 至 {saved[0]['end']}，考试期间学生端问答将关闭。"


def clear_exam_ui() -> str:
    """清除考试时段，恢复问答。"""
    save_windows([])
    set_exam_windows([])
    return "已清除考试时段，问答恢复开放。"


# ---------------------- 知识库管理 ----------------------
def _kb_snapshot():
    """知识库现状 + 文档清单 + 下拉选项。"""
    stats = kb_stats()
    docs = list_documents()
    stats_md = (
        f"**知识库现状**：{stats['documents']} 份文档｜{stats['chunks']} 个文本块｜"
        f"课程：{'、'.join(stats['courses']) or '（空）'}"
    )
    rows = [[d["course"], d["source_file"], d["chunks"], d["hash"], d["doc_version"]] for d in docs]
    choices = [f"{d['source_file']}｜{d['course']}" for d in docs]
    return stats_md, pd.DataFrame(rows, columns=KB_COLUMNS), gr.update(choices=choices, value=None)


def refresh_kb():
    """刷新知识库概览与文档清单。"""
    return _kb_snapshot()


def delete_kb_doc(choice: str | None, confirmed: bool):
    """删除所选文档的全部分块并重建 BM25 索引。"""
    if not choice:
        return "请先选择要删除的文档。", *_kb_snapshot()
    if not confirmed:
        return "请先勾选「确认删除所选文档的全部分块」。", *_kb_snapshot()
    source_file = choice.split("｜")[0]
    try:
        res = delete_document(source_file)
        msg = f"已删除 `{source_file}` 的 {res['chunks_deleted']} 个文本块，BM25 索引已重建（{res['bm25_chunks']} 块）。"
    except ValueError as exc:
        msg = f"删除失败：{exc}"
    stats_md, df, upd = _kb_snapshot()
    return msg, stats_md, df, upd


def reindex_kb():
    """重建 BM25 索引。"""
    res = rebuild_index()
    stats_md, df, upd = _kb_snapshot()
    return f"BM25 索引已重建，共 {res['bm25_chunks']} 个文本块。", stats_md, df, upd


def refresh_feedback():
    """学生反馈统计与最近 50 条。"""
    st = feedback_stats()
    rows = [
        [
            r.get("time", ""),
            "👍" if r.get("vote") == "up" else "👎",
            r.get("scene", ""),
            r.get("question", ""),
            (r.get("answer", "") or "").replace("\n", " ")[:40],
        ]
        for r in list_feedback(limit=50)
    ]
    md = f"**学生反馈**：共 {st['total']} 条｜👍 {st['up']}｜👎 {st['down']}"
    return md, pd.DataFrame(rows, columns=FB_COLUMNS)


def build_ui() -> gr.Blocks:
    with gr.Blocks(title="AI_EDU 教学智能体 · 课程知识库问答") as demo:
        gr.Markdown("### AI_EDU 教学智能体 · 课程与项目知识库问答")
        with gr.Tabs():
            with gr.Tab("学生端"):
                with gr.Row():
                    scene = gr.Radio(list(SCENE_LABEL), value="概念答疑", label="场景")
                    hint = gr.Slider(1, 3, value=1, step=1, label="作业提示等级（仅作业求解）")
                question = gr.Textbox(label="你的问题", lines=2, placeholder="例如：TCP 三次握手的过程是怎样的？")
                ask_btn = gr.Button("提问", variant="primary")
                status_md = gr.Markdown()
                with gr.Row():
                    answer_md = gr.Markdown(label="回答")
                    refs_md = gr.HTML(
                        '<div style="color:#888;font-size:13px;">提问后显示引用出处，点击引用编号可查看原文并高亮对应文本块。</div>'
                    )
                usage_md = gr.Markdown(_usage_md())
                ask_btn.click(
                    ask_ui,
                    inputs=[question, scene, hint],
                    outputs=[answer_md, refs_md, status_md, usage_md],
                )
                with gr.Row():
                    up_btn = gr.Button("👍 有帮助")
                    down_btn = gr.Button("👎 没帮助")
                feedback_md = gr.Markdown()
                up_btn.click(feedback_up, inputs=[question, answer_md, scene], outputs=[feedback_md])
                down_btn.click(feedback_down, inputs=[question, answer_md, scene], outputs=[feedback_md])

            with gr.Tab("导师端"):
                with gr.Row():
                    status_filter = gr.Radio(["全部", "pending", "answered", "closed"], value="pending", label="按状态过滤")
                    refresh_btn = gr.Button("刷新队列")
                ticket_df = gr.Dataframe(
                    value=pd.DataFrame([], columns=TICKET_COLUMNS),
                    headers=TICKET_COLUMNS,
                    interactive=False,
                    label="工单队列（最近 100 条）",
                )
                ticket_pick = gr.Dropdown(choices=[], label="选择工单（ID｜状态｜问题前 30 字）")
                detail_md = gr.Markdown("请选择一条工单。")
                answer_box = gr.Textbox(label="导师回答", lines=3)
                with gr.Row():
                    submit_btn = gr.Button("提交回答", variant="primary")
                    backfill_btn = gr.Button("回灌知识库")
                result_md = gr.Markdown()

                refresh_btn.click(refresh_tickets, inputs=[status_filter], outputs=[ticket_pick, ticket_df, detail_md])
                ticket_pick.change(show_ticket, inputs=[ticket_pick], outputs=[detail_md])
                submit_btn.click(submit_answer, inputs=[ticket_pick, answer_box], outputs=[result_md])
                backfill_btn.click(do_backfill, inputs=[ticket_pick], outputs=[result_md])

                gr.Markdown("---")
                gr.Markdown("### 考试时段开关（教学护栏）")
                exam_status_md = gr.Markdown(exam_snapshot_md())
                _now = datetime.now()
                with gr.Row():
                    exam_start = gr.Textbox(
                        label="开始时间（YYYY-MM-DD HH:MM）",
                        value=_now.strftime("%Y-%m-%d %H:%M"),
                    )
                    exam_end = gr.Textbox(
                        label="结束时间（YYYY-MM-DD HH:MM）",
                        value=(_now + timedelta(hours=2)).strftime("%Y-%m-%d %H:%M"),
                    )
                with gr.Row():
                    exam_set_btn = gr.Button("设置考试时段（对考生关闭问答）", variant="stop")
                    exam_clear_btn = gr.Button("清除考试时段（恢复开放）")
                exam_msg_md = gr.Markdown()
                exam_set_btn.click(set_exam_ui, inputs=[exam_start, exam_end], outputs=[exam_msg_md]).then(
                    exam_snapshot_md, outputs=[exam_status_md]
                )
                exam_clear_btn.click(clear_exam_ui, outputs=[exam_msg_md]).then(
                    exam_snapshot_md, outputs=[exam_status_md]
                )
                demo.load(refresh_tickets, inputs=[status_filter], outputs=[ticket_pick, ticket_df, detail_md])
                demo.load(exam_snapshot_md, outputs=[exam_status_md])

            with gr.Tab("知识库管理"):
                kb_stats_md = gr.Markdown("点击「刷新清单」查看知识库现状。")
                kb_df = gr.Dataframe(
                    value=pd.DataFrame([], columns=KB_COLUMNS),
                    headers=KB_COLUMNS,
                    interactive=False,
                    label="文档清单（按来源文件聚合）",
                )
                kb_pick = gr.Dropdown(choices=[], label="选择要删除的文档（来源文件｜课程）")
                with gr.Row():
                    kb_refresh_btn = gr.Button("刷新清单")
                    confirm_del = gr.Checkbox(label="确认删除所选文档的全部分块", value=False)
                    kb_del_btn = gr.Button("删除所选文档", variant="stop")
                    kb_reindex_btn = gr.Button("重建 BM25 索引")
                kb_msg_md = gr.Markdown()
                gr.Markdown("---")
                fb_stats_md = gr.Markdown("点击「刷新反馈」查看学生点赞/点踩记录。")
                fb_df = gr.Dataframe(
                    value=pd.DataFrame([], columns=FB_COLUMNS),
                    headers=FB_COLUMNS,
                    interactive=False,
                    label="学生反馈（最近 50 条）",
                )
                fb_refresh_btn = gr.Button("刷新反馈")

                kb_refresh_btn.click(refresh_kb, inputs=[], outputs=[kb_stats_md, kb_df, kb_pick])
                kb_del_btn.click(
                    delete_kb_doc,
                    inputs=[kb_pick, confirm_del],
                    outputs=[kb_msg_md, kb_stats_md, kb_df, kb_pick],
                )
                kb_reindex_btn.click(
                    reindex_kb,
                    inputs=[],
                    outputs=[kb_msg_md, kb_stats_md, kb_df, kb_pick],
                )
                fb_refresh_btn.click(refresh_feedback, inputs=[], outputs=[fb_stats_md, fb_df])
    return demo


if __name__ == "__main__":
    build_ui().launch(server_name="127.0.0.1", server_port=7860, inbrowser=True)