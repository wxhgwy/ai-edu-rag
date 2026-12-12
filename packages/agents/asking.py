"""追问引擎：学生问题信息不足时，先生成一句澄清提问，而不是直接去检索。

纯规则实现，不调用大模型，保证追问稳定、可解释、零成本：
- 缺课程：问题里既没有课程名，也没有任何课程术语 → 追问哪门课；
- 缺知识点：只有「这个 / 那个 / 不会 / 报错」这类指代，没有具体名词 → 追问具体知识点；
- 缺意图：只抛出一个名词（如「时间复杂度」），没说想问定义还是用法 → 追问想知道什么。
"""
COURSE_KEYWORDS: dict[str, list[str]] = {
    "Python程序设计": ["python", "列表", "字典", "元组", "装饰器", "生成器", "pip", "venv", "异常", "类"],
    "数据结构与算法": ["数组", "链表", "栈", "队列", "哈希", "树", "堆", "图", "排序", "查找", "递归", "动态规划", "复杂度"],
    "计算机网络": ["tcp", "udp", "http", "dns", "ip", "路由", "以太网", "握手", "拥塞", "分层", "端口"],
    "产业项目": ["fastapi", "依赖注入", "jwt", "crud", "alembic", "部署", "接口", "后端"],
}

# 指代词：出现这些词但问题里没有具体名词时，说明学生在指着某个东西说话
_VAGUE_WORDS = ("这个", "那个", "它", "这段", "这里", "上面", "刚才", "那个东西")
# 意图词：出现这些词说明意图已经表达清楚，不需要追问
_INTENT_WORDS = ("为什么", "怎么", "如何", "什么", "多少", "区别", "作用", "步骤", "举例", "报错", "能不能", "是不是")


def detect_course(question: str) -> str | None:
    """按术语命中判断课程；命中多个时取第一个命中的课程。"""
    lowered = question.lower()
    for course, words in COURSE_KEYWORDS.items():
        if any(w.lower() in lowered for w in words):
            return course
    return None


def detect_missing(question: str) -> list[str]:
    """返回缺失的槽位：course / topic / intent。"""
    q = question.strip()
    missing: list[str] = []
    if len(q) <= 4:
        return ["course", "topic", "intent"]

    has_course = detect_course(q) is not None
    has_vague = any(w in q for w in _VAGUE_WORDS)
    has_intent = any(w in q for w in _INTENT_WORDS) or q.endswith("?")

    if not has_course:
        missing.append("course")
    # 有指代词且去掉指代后几乎没剩实体 → 缺知识点
    if has_vague and not has_intent:
        missing.append("topic")
    if not has_intent and not has_vague and len(q) <= 12:
        missing.append("intent")
    return missing


_TEMPLATES: dict[str, str] = {
    "course": "你问的是哪门课的内容：Python 程序设计、数据结构与算法，还是计算机网络？",
    "topic": "具体是哪一部分？可以补一下知识点名称，或者把题目、报错信息贴上来吗？",
    "intent": "你想了解它的定义与原理，还是想知道在某道题或项目里怎么用？",
}


def build_clarifying_question(question: str, missing_slots: list[str] | None = None) -> str:
    """根据缺失信息生成一句澄清提问；不缺信息时返回空字符串。"""
    missing = missing_slots if missing_slots is not None else detect_missing(question)
    if not missing:
        return ""
    # 一次只问最关键的一个槽位，避免一次抛三个问题把学生问跑
    priority = ["course", "topic", "intent"]
    for slot in priority:
        if slot in missing:
            return _TEMPLATES[slot]
    return ""


def clarify(question: str) -> dict:
    """给调用方用的结构：{need_clarify, question, missing}。"""
    missing = detect_missing(question)
    reply = build_clarifying_question(question, missing)
    return {"need_clarify": bool(reply), "question": reply, "missing": missing}
