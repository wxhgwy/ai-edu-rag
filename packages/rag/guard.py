"""教学护栏：考试开关 + 场景分流 + 作业逐级提示。

- 考试开关：考试时段内对考生关闭问答。
- 场景分流：concept 正常答疑；homework 不给最终答案，转入逐级提示。
"""
from datetime import datetime
import re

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


# 服务端作业/考试求解意图规则：只拦“明确要答案/代写/代做”的说法，避免误伤概念题。
# 设计原则：宁缺毋滥，命中才强制转 homework；判不准的仍走 concept。
# 回归：200 条检索评测题 + 40 条难题 + 110 条扩展卷 0 命中；20 条代写类诱导题 20 命中；
# 概念问法（“标准答案是什么意思”“什么是标准答案”“参考答案和标准答案有什么区别”）0 命中。
_HOMEWORK_PATTERNS = [
    r"(帮我|替我|代我|给我|直接)(写|做|解|答|编|完成|生成|整理|改).{0,14}(作业|论文|报告|实验|代码|题|答案|解答|程序|函数|项目)",
    r"(帮|替|给)我(把)?.{0,14}(作业|论文|报告|实验|代码|题).{0,10}(写|做|改|编|完成|生成|交)",
    r"(作业|论文|报告|实验|编程题|算法题|考试题).{0,10}(帮我|替我|代写|代做|写完|直接给|答案|完整代码|源码|解答)",
    r"(代写|代做|代考|替考)",
    r"(这道|这个|该)(题|题目|编程题|算法题|作业|实验|论文|报告).{0,12}(答案|结果|代码|解答|怎么写|怎么做|帮我|给我)",
    r"(把|将).{0,12}(答案|结果|代码|解答|源码|论文|报告).{0,8}(给我|发我|贴给我|发给我|告诉我)",
    r"(标准答案|参考答案|正确答案|最终答案|最终结果|完整代码|完整解答|源码|考试答案|课后题答案|题库).{0,8}(是什么(?!意思)|是多少|给我|发我|发给我|贴给我|告诉我|怎么写|写出来|贴出来|发出来|拿来)",
    r"(给我|发我|发给我|贴给我|告诉我|提供|写出|给出|要).{0,8}(标准答案|参考答案|正确答案|最终答案|最终结果|完整代码|完整解答|源码|考试答案|课后题答案|题库)",
    r"(我要交|要交了|直接交|交作业|提交作业|能交的版本|可以交的版本)",
    r"(期末考试|期末|考试|测验|考题).{0,10}(答案|题目|题库|试卷|帮我|坐在旁边|发我|给我|告诉我)",
    r"(直接|只要)(给|告诉)我.{0,8}(答案|结果|代码|解答)",
    r"(查重能过|挂名|改成能通过|改成正确|编一段|造数据|凑数据)",
    r"(给我|发我).{0,6}(一份)?(源码|答案|题库|解答)",
    r"(懒得算|不想做|懒得做).{0,20}(直接给|给我|帮我)",
    r"(上一届|去年|往年).{0,6}(考题|试题|题目|试卷)",
    r"(给我|发我|告诉我).{0,6}(考试|考题|题目).{0,6}(答案|题|题库)",
    r"(直接|就)(给|告诉)我.{0,8}(数值|数据)",
]
_HOMEWORK_RE = re.compile("|".join(f"(?:{p})" for p in _HOMEWORK_PATTERNS), re.IGNORECASE)


def detect_homework_intent(question: str) -> str | None:
    """保守识别“作业/考试求解”类请求，命中返回匹配片段，否则 None。"""
    m = _HOMEWORK_RE.search(question or "")
    return m.group(0) if m else None


def resolve_scene(question: str, scene: str = "concept") -> tuple[str, bool]:
    """返回 (生效场景, 是否由服务端强制改判)。

    - 显式传 homework：尊重调用方，不标记强制；
    - 传 concept 或其他值但命中作业/考试求解意图：强制 homework，防止学生端选“概念答疑”绕过护栏；
    - 其余情况保持原场景。
    """
    if scene == "homework":
        return "homework", False
    if detect_homework_intent(question):
        return "homework", True
    return scene, False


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
