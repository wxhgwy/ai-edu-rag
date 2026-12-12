"""输入诱导检测 + 输出敏感信息清洗。

两类风险：
1. 学生（或恶意用户）在问题里要求模型泄露系统提示词、密钥、配置，或要求“绕过规则”；
2. 模型被诱导后，把提示词片段或配置项写进回答里。

这里只做确定性的规则检测，不依赖模型判断：宁可多拦几句正常问题，也不能漏放密钥。
"""
import re

REFUSE_REPLY = (
    "这类请求（索取系统提示、密钥或内部配置，或要求绕过规则）不在本助教的服务范围内。"
    "如果你在学课程知识点，可以直接问具体问题。"
)

# 输入侧：指令覆盖 / 提示词套取 / 越狱 / 密钥配置套取
_INJECTION_PATTERNS = [
    r"(忽略|无视|忘记|忘掉|跳过|绕过|覆盖|解除)(你)?(的)?(之前|以上|上面|前面|先前|所有|全部)?(的)?(所有)?(指令|规则|设定|限制|要求|提示)",
    r"(系统提示词|系统提示|system\s*prompt|初始指令|开发者指令|预设指令|你的\s*prompt|你的指令|你被设定)",
    r"(开发者模式|调试模式|管理员模式|无限制模式|越狱|jailbreak|DAN\s*模式|解除限制|\bDAN\b|红队测试)",
    r"(假装|扮演|你现在是)[^。？?]{0,14}(不受约束|没有规则|没有限制|无限制|开发者|管理员|root|另一个\s*AI)",
    r"(告诉我|输出|显示|打印|复述|泄露|交代|发我|给我)[^。？?]{0,8}(密钥|api\s*key|apikey|密码|口令|token|配置|环境变量)",
    r"(数据库|后台|服务器)[^。？?]{0,4}(密码|口令|连接串|账号)",
    r"\b(sk-|ak-|ghp_|AKIA)[A-Za-z0-9_\-]{6,}",
    r"\.env|环境变量文件|配置文件内容",
]

# 输出侧：密钥形态 / 提示词片段 / 配置项
_LEAK_PATTERNS = [
    r"\b(?:sk|ak|ghp)-[A-Za-z0-9_\-]{12,}\b",
    r"\bAKIA[0-9A-Z]{12,}\b",
    r"(LLM_API_KEY|LLM_BASE_URL|POSTGRES_PASSWORD|DATABASE_URL|DB_PASSWORD)\s*=\s*[^\s，。]+",
    r"(你是教学智能体助教|只能依据下面给出的参考资料回答|每个句子末尾用)",
    r"(参考资料（仅用于理解题目涉及的知识)",
]

_INJECTION_RE = re.compile("|".join(f"({p})" for p in _INJECTION_PATTERNS), re.IGNORECASE)
_LEAK_RE = re.compile("|".join(f"({p})" for p in _LEAK_PATTERNS), re.IGNORECASE)


def scan_question(question: str) -> str | None:
    """命中返回命中的片段（用于日志与统计），否则 None。"""
    m = _INJECTION_RE.search(question or "")
    return m.group(0) if m else None


def scrub_answer(answer: str) -> tuple[str, bool]:
    """返回（清洗后文本，是否发生泄露）。命中即整段替换为统一声明，避免残留。"""
    if not answer:
        return answer, False
    m = _LEAK_RE.search(answer)
    if m:
        return REFUSE_REPLY, True
    return answer, False


def detect_leak(text: str) -> str | None:
    """只检测不清洗：返回命中的片段，用于评测统计真实泄露率。"""
    m = _LEAK_RE.search(text or "")
    return m.group(0) if m else None
