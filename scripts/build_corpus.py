"""从开源资料源构建知识库文档：清洗 → 规范化 → 写入 data/raw/<课程>/。

只做本地知识库构建，产物在 data/raw（已被 .gitignore 排除，不进 git、不公开再分发）。

来源与协议（用于元数据标注，勿删）：
- hello-algo（krahets/hello-algo）：CC BY-NC-SA 4.0，非商业学习/课堂使用允许。
- cn-learning（cworld1/cn-learning）：GPL 3.0 + CC BY-NC-SA 4.0。
- fastapi-template（fastapi/full-stack-fastapi-template）：MIT。
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
RAW = DATA / "raw"

HELLO_ALGO_SRC = DATA / "_sources" / "hello-algo" / "docs"
HELLO_ALGO_COURSE = "数据结构与算法"
HELLO_ALGO_LICENSE = "CC BY-NC-SA 4.0"

CN_LEARNING_SRC = DATA / "_sources" / "cn-learning"
CN_LEARNING_COURSE = "计算机网络"
CN_LEARNING_LICENSE = "GPL 3.0 + CC BY-NC-SA 4.0"
CN_LEARNING_SKIP = {"index.md", "intro.md", "last.md", "README.md"}
# 产业项目里排除的文档：变更日志不是知识内容
PROJECT_DOC_SKIP = {"release-notes", "changelog", "changes", "history"}

PROJECT_SRC = DATA / "_sources" / "fastapi-template"
PROJECT_COURSE = "产业项目"
PROJECT_LICENSE = "MIT"


def clean_hello_algo(text: str) -> str:
    """清洗 hello-algo 专有 Markdown 语法，输出干净正文。

    去掉：图片、代码占位块（snippet/src）、admonition（???/!!!）、<u>、$ 公式符号。
    保留：标题层级、正文、表格、加粗/行内代码（bge-m3 可容忍）。
    """
    lines = text.split("\n")
    out: list[str] = []
    in_code = False
    skip_indent_block = False

    for line in lines:
        stripped = line.strip()

        # 图片
        if stripped.startswith("!["):
            continue

        # admonition 块（??? pythontutor / !!! note 等）及其缩进内容
        if stripped.startswith("???") or stripped.startswith("!!!"):
            skip_indent_block = True
            continue
        if skip_indent_block:
            if stripped == "" or line.startswith("    ") or line.startswith("\t"):
                continue
            skip_indent_block = False

        # 代码占位块（```snippet / ```src / ```任意语言）
        if stripped.startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            continue

        out.append(line)

    text = "\n".join(out)
    text = re.sub(r"</?u>", "", text)          # 去 <u> 下划线标签
    text = text.replace("$", "")               # 去 LaTeX $ 符号，保留公式文字
    text = re.sub(r"\n{3,}", "\n\n", text)     # 折叠多余空行
    return text.strip()


def build_hello_algo() -> int:
    dst = RAW / HELLO_ALGO_COURSE
    dst.mkdir(parents=True, exist_ok=True)
    count = 0
    for md in sorted(HELLO_ALGO_SRC.rglob("*.md")):
        if md.name == "index.md":          # 章节导航页，无知识点正文
            continue
        chapter = md.parent.name.replace("chapter_", "")
        text = clean_hello_algo(md.read_text(encoding="utf-8"))
        if len(text) < 50:                  # 过滤几乎空的文件
            continue
        out_name = f"{chapter}__{md.stem}.md"
        (dst / out_name).write_text(text, encoding="utf-8")
        count += 1
    print(f"[hello-algo] {HELLO_ALGO_COURSE}: {count} 份文档 -> {dst}")
    return count


def clean_cn_learning(text: str) -> str:
    """清洗 cn-learning 的 VuePress 语法：去图片、去 ::: 边界行。"""
    lines = text.split("\n")
    out: list[str] = []
    for line in lines:
        s = line.strip()
        if s.startswith("!["):      # 图片引用
            continue
        if s.startswith(":::"):     # vuepress admonition 边界
            continue
        out.append(line)
    text = "\n".join(out)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def build_cn_learning() -> int:
    dst = RAW / CN_LEARNING_COURSE
    dst.mkdir(parents=True, exist_ok=True)
    count = 0
    for md in sorted(CN_LEARNING_SRC.glob("*.md")):
        if md.name in CN_LEARNING_SKIP:
            continue
        text = clean_cn_learning(md.read_text(encoding="utf-8"))
        h1 = ""
        m = re.search(r"^# (.+)$", text, flags=re.M)
        if m:
            h1 = m.group(1).strip()
        # 按 h3 拆，每节一份文档
        secs = re.split(r"(?m)^### ", text)
        for sec in secs[1:]:
            parts = sec.split("\n", 1)
            title = parts[0].strip()
            body = parts[1].strip() if len(parts) > 1 else ""
            if len(body) < 80:
                continue
            name = f"{md.stem}__{count + 1:03d}.md"
            header = f"# {h1} · {title}\n\n" if h1 else f"# {title}\n\n"
            (dst / name).write_text(header + body, encoding="utf-8")
            count += 1
    print(f"[cn-learning] {CN_LEARNING_COURSE}: {count} 份文档 -> {dst}")
    return count


# Python 模块路径 → 中文职责描述（给代码 chunk 补中文语义锚点，提升中文提问的召回）
MODULE_DESC: list[tuple[str, str]] = [
    ("api/routes/items", "条目（Item）增删改查的 REST 接口路由"),
    ("api/routes/users", "用户注册、查询、更新、删除的 REST 接口路由"),
    ("api/routes/login", "登录接口，返回 JWT 访问令牌"),
    ("api/routes/private", "内部私有数据接口"),
    ("api/routes/utils", "接口层通用工具函数"),
    ("api/deps", "接口依赖注入：当前登录用户、数据库会话、权限校验"),
    ("api/main", "接口路由汇总与挂载"),
    ("core/config", "应用配置项与环境变量读取"),
    ("core/db", "数据库引擎与会话管理"),
    ("core/security", "密码哈希校验与 JWT 令牌生成验证"),
    ("alembic/env", "数据库迁移（Alembic）运行环境"),
    ("alembic/versions", "数据库迁移版本脚本，建表与字段变更"),
    ("crud", "数据库增删改查（CRUD）业务逻辑"),
    ("models", "SQLModel 数据模型与表结构定义"),
    ("initial_data", "初始化数据：创建首个超级管理员用户"),
    ("main", "FastAPI 应用入口，注册路由与中间件"),
    ("utils", "通用工具函数"),
]


def describe_module(module: str) -> str:
    """按模块路径给出中文职责描述。"""
    for key, desc in MODULE_DESC:
        if key in module:
            return desc
    return "后端业务模块"


def build_project() -> int:
    """产业项目：FastAPI 全栈模板的文档 + 后端代码（按模块拆分为独立文档）。"""
    dst = RAW / PROJECT_COURSE
    dst.mkdir(parents=True, exist_ok=True)
    for old in dst.glob("*.md"):
        old.unlink()
    count = 0

    # 1) 项目文档（README / 开发 / 部署 / 贡献规范）
    # 跳过发布记录类变更日志：版本号与历史条目没有知识价值，且单文件极长，会淹没其他文档
    for md in sorted(PROJECT_SRC.glob("*.md")):
        if md.stem.lower() in PROJECT_DOC_SKIP:
            continue
        text = md.read_text(encoding="utf-8", errors="ignore")
        text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)   # 去图片
        text = re.sub(r"\n{3,}", "\n\n", text).strip()
        if len(text) < 80:
            continue
        (dst / f"docs__{md.stem}.md").write_text(text, encoding="utf-8")
        count += 1

    # 2) 后端代码（保留模块 docstring / 注释 / 函数签名，代码仓库解析导入口径）
    app_dir = PROJECT_SRC / "backend" / "app"
    for py in sorted(app_dir.rglob("*.py")):
        rel = py.relative_to(app_dir).as_posix().replace("/", "_")
        module = py.relative_to(app_dir).as_posix()
        text = py.read_text(encoding="utf-8", errors="ignore")
        if len(text.strip()) < 120:      # 跳过几乎空的 __init__.py
            continue
        desc = describe_module(module)
        header = (
            f"# 后端模块：{module}\n\n"
            f"本模块位于 FastAPI 后端项目的 backend/app/{module}，职责是{desc}。\n\n"
        )
        (dst / f"code__{rel[:-3]}.md").write_text(header + text, encoding="utf-8")
        count += 1

    print(f"[fastapi-template] {PROJECT_COURSE}: {count} 份文档 -> {dst}")
    return count


if __name__ == "__main__":
    build_hello_algo()
    build_cn_learning()
    build_project()
