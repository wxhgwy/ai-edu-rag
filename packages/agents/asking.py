"""追问引擎：学生问题信息不足时，先生成一句澄清提问，而不是直接去检索。

纯规则实现，不调用大模型，保证追问稳定、可解释、零成本：
- 缺课程：问题里既没有课程名，也没有任何课程术语 → 追问哪门课；
- 缺知识点：只有「这个 / 那个 / 不会 / 报错」这类指代，没有具体名词 → 追问具体知识点；
- 缺意图：只抛出一个名词（如「时间复杂度」），没说想问定义还是用法 → 追问想知道什么。
"""
import re

COURSE_KEYWORDS: dict[str, list[str]] = {
    "Python程序设计": [
        "python", "列表", "字典", "元组", "集合", "装饰器", "生成器", "迭代器", "yield", "pip", "venv",
        "虚拟环境", "异常", "except", "finally", "raise", "try", "继承", "多态", "类的", "类定义", "class",
        "with 语句", "列表推导式", "match", "浮点数", "float", "函数", "模块", "文件读写",
    ],
    "数据结构与算法": [
        "数组", "链表", "栈", "队列", "双端队列", "哈希", "二叉树", "平衡树", "avl", "红黑树", "堆", "图",
        "排序", "查找", "二分", "递归", "迭代", "动态规划", "背包", "复杂度", "贪心", "回溯", "分治",
        "广度优先", "深度优先", "遍历", "n 皇后", "编辑距离", "top-k",
    ],
    "计算机网络": [
        "tcp", "udp", "http", "dns", "ip", "mac", "arp", "nat", "路由", "以太网", "握手", "挥手",
        "拥塞", "流量控制", "分层", "端口", "交换机", "帧", "cookie", "报文", "传输层", "应用层", "链路层", "网络层",
    ],
    "产业项目": [
        "fastapi", "依赖注入", "depends", "jwt", "crud", "alembic", "sqlmodel", "部署", "接口", "后端",
        "项目", "登录", "令牌", "数据模型", "路由函数", "中间件", "pydantic",
    ],
}

# 泛化词：多门课都会说，只给 1 分权重。否则「DNS 解析里的递归」会被算成数据结构。
_WEAK_WORDS = {"递归", "迭代", "遍历", "继承", "函数", "模块", "异常", "项目", "接口", "路由", "栈", "堆", "图", "帧", "try", "match"}
_ASCII_TERM = re.compile(r"^[a-z0-9\-\. ]+$")

# 指代词：出现这些词但问题里没有具体名词时，说明学生在指着某个东西说话
_VAGUE_WORDS = ("这个", "那个", "它", "这段", "这里", "上面", "刚才", "那个东西")
# 意图词：出现这些词说明意图已经表达清楚，不需要追问
_INTENT_WORDS = ("为什么", "怎么", "如何", "什么", "多少", "区别", "作用", "步骤", "举例", "报错", "能不能", "是不是")


def _course_score(lowered: str, words: list[str]) -> int:
    """按命中关键词加权求和：长词权重高，泛化词只给 1 分；ASCII 词按词边界匹配。"""
    total = 0
    for w in words:
        wl = w.lower()
        if _ASCII_TERM.match(wl):
            if not re.search(rf"(?<![a-z0-9]){re.escape(wl)}(?![a-z0-9])", lowered):
                continue
        elif wl not in lowered:
            continue
        total += 1 if wl in _WEAK_WORDS else max(1, len(wl))
    return total


def detect_course(question: str) -> str | None:
    """按术语命中给各课程打分，取最高分；全部为 0 时返回 None。

    旧版是「先命中谁算谁」，结果「计数排序适用于什么类型的数据」因为「类型」里的「类」
    被判成 Python，「DNS 解析中的递归」被判成数据结构。改成加权打分后这两类都不再误判。
    """
    lowered = question.lower()
    best_course: str | None = None
    best_score = 0
    for course, words in COURSE_KEYWORDS.items():
        score = _course_score(lowered, words)
        if score > best_score:
            best_course, best_score = course, score
    return best_course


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


_ASK_PUNCT = re.compile(r"[\s，。？！、,.?!;:：\"'“”‘’（）()【】\[\]]+")


def should_clarify_for_ask(question: str, max_len: int = 8) -> bool:
    """问答主链路的保守追问判据：去掉空白标点后不超过 8 字且缺少关键信息才先澄清。

    评测集中的完整问题最短为 10 字，此规则不改变现有检索与拒答指标；
    只拦截“时间复杂度”“帮我看看”“这个报错怎么办”这类明显信息不足的短问题。
    """
    clean = _ASK_PUNCT.sub("", question or "")
    if not clean or len(clean) > max_len:
        return False
    return clarify(question)["need_clarify"]
