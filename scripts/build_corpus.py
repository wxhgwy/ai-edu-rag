"""从开源资料源构建知识库文档：清洗 → 规范化 → 写入 data/raw/<课程>/。

只做本地知识库构建，产物在 data/raw（已被 .gitignore 排除，不进 git、不公开再分发）。

来源与协议（用于元数据标注，勿删）：
- hello-algo（krahets/hello-algo）：CC BY-NC-SA 4.0，非商业学习/课堂使用允许。
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
RAW = DATA / "raw"

HELLO_ALGO_SRC = DATA / "_sources" / "hello-algo" / "docs"
HELLO_ALGO_COURSE = "数据结构与算法"
HELLO_ALGO_LICENSE = "CC BY-NC-SA 4.0"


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


if __name__ == "__main__":
    build_hello_algo()
