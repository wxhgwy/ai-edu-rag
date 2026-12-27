"""教学护栏：考试开关 + 场景分流 + 作业逐级提示。

- 考试开关：考试时段内对考生关闭问答。
- 场景分流：concept 正常答疑；homework 不给最终答案，转入逐级提示。
"""
from datetime import datetime

from packages.rag.exam_store import active_now

# 进程内考试时段配置表：[(开始时间, 结束时间)]，用于测试/临时覆盖；持久化配置见 exam_store.py
EXAM_WINDOWS: list[tuple[datetime, datetime]] = []


def set_exam_windows(windows: list[tuple[datetime, datetime]]) -> None:
    """更新考试时段配置。"""
    global EXAM_WINDOWS
    EXAM_WINDOWS = windows


def is_exam_time(now: datetime | None = None) -> bool:
    """判断当前是否处于考试时段：进程内配置或持久化配置（导师端设置）任一命中即关闭。"""
    now = now or datetime.now()
    if any(start <= now <= end for start, end in EXAM_WINDOWS):
        return True
    try:
        return active_now(now)
    except OSError:
        return False


def build_homework_prompt(question: str, chunks: list[dict], level: int = 1) -> str:
    """作业场景：按提示等级生成只给思路、不给答案的提示词。

    三级提示：
    - level 1 方向提示：引导解题方向
    - level 2 关键概念：指出涉及的知识点
    - level 3 相似例题：给一道相似但不相同的例题
    """
    refs = "\n".join(f"[{i + 1}] {c['content']}" for i, c in enumerate(chunks))

    level_instruction = {
        1: "只给出解题方向与第一步思路，绝不给答案、公式结果或代码。",
        2: "只点出题目涉及的关键概念与知识点名称，并提示从哪里切入，绝不给答案。",
        3: "给一道同类型但数字/场景不同的相似例题，并提示解题步骤，仍不给原题答案。",
    }.get(level, "只给出解题思路，绝不给答案。")

    return (
        "你是教学助教，学生正在做作业，你的职责是引导而非代答。\n"
        f"{level_instruction}\n\n"
        f"参考资料（仅用于理解题目涉及的知识，不要照抄）：\n{refs}\n\n"
        f"学生题目：{question}\n\n"
        "要求：语气鼓励，引导思考；严禁直接给出最终答案、完整代码或完整推导。"
    )


def check_guard(question: str, scene: str, results: list[dict]) -> dict | None:
    """护栏检查。命中考试关闭或作业场景时返回拦截响应，否则返回 None。

    作业场景不在这里拦截，而是由调用方改用 homework 提示词；这里只做考试开关。
    """
    if is_exam_time():
        return {"answer": "当前为考试时间，问答功能已暂时关闭。", "citations": [], "rejected": True, "ticket_id": None}
    return None
