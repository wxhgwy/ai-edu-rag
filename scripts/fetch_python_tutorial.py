"""抓取 Python 官方中文教程（docs.python.org/zh-cn/3/tutorial/），按节拆成 Markdown 文档。

来源与协议：Python 官方文档（原文 PSF License 2.0，翻译 CC0 贡献协议）。
产物写入 data/raw/Python程序设计/（已被 .gitignore 排除，不入 git）。
"""
import re
import time
from pathlib import Path

import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent.parent
DST = ROOT / "data" / "raw" / "Python程序设计"

BASE = "https://docs.python.org/zh-cn/3/tutorial/"
PAGES = [
    "appetite", "interpreter", "introduction", "controlflow", "datastructures",
    "modules", "inputoutput", "errors", "classes", "stdlib", "stdlib2",
    "venv", "whatnow", "interactive", "floatingpoint", "appendix",
]

HEADERS = {"User-Agent": "Mozilla/5.0 (course corpus builder; educational use)"}


def fetch(url: str) -> bytes:
    r = requests.get(url, timeout=30, headers=HEADERS)
    r.raise_for_status()
    # 用原始字节交给 BeautifulSoup 检测编码（页面 meta 误声明 ISO-8859-1，实为 UTF-8）
    return r.content


def html_to_markdown(html: bytes) -> str:
    soup = BeautifulSoup(html, "lxml")
    body = soup.find("div", class_="body") or soup.find("main") or soup.body
    if body is None:
        return ""

    # 代码块 → ```python 围栏
    for pre in body.find_all("pre"):
        pre.replace_with("\n```python\n" + pre.get_text() + "\n```\n")

    # 标题 → Markdown 标题，去掉锚点符号 ¶
    for h in body.find_all(["h1", "h2", "h3", "h4"]):
        level = int(h.name[1])
        h.replace_with("\n" + "#" * level + " " + h.get_text(" ", strip=True).replace("¶", "").strip() + "\n")

    # 方法签名（dt）内联合并为一行
    for dt in body.find_all("dt"):
        dt.replace_with(dt.get_text("", strip=True) + "\n")

    # 提示框（note / warning / tip）
    for adm in body.find_all("div", class_=re.compile("admonition")):
        title = adm.find("p", class_="admonition-title")
        label = title.get_text(strip=True) if title else "提示"
        adm.replace_with(f"\n[{label}]\n" + adm.get_text(" ", strip=True) + "\n")

    # 块级元素：内联合并、块间换行
    for blk in body.find_all(["p", "li", "dd", "tr"]):
        blk.replace_with(blk.get_text(" ", strip=True) + "\n")

    text = body.get_text(" ")
    text = text.replace("¶", "")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def split_sections(md: str) -> list[tuple[str, str]]:
    """按 h2（## ）拆成 (标题, 正文) 列表；无 h2 时整篇为一段。"""
    # 标题占位，先按 '## ' 行切
    lines = md.split("\n")
    sections: list[tuple[str, str]] = []
    cur_title = ""
    cur_body: list[str] = []
    for line in lines:
        if line.startswith("## "):
            if cur_body or cur_title:
                sections.append((cur_title, "\n".join(cur_body).strip()))
            cur_title = line[3:].strip()
            cur_body = []
        else:
            cur_body.append(line)
    if cur_body or cur_title:
        sections.append((cur_title, "\n".join(cur_body).strip()))
    return [(t, b) for t, b in sections if b and len(b) >= 40]


def build() -> int:
    # 清空旧文件后重建（避免历史乱码文件残留）
    if DST.exists():
        for old in DST.glob("*.md"):
            old.unlink()
    DST.mkdir(parents=True, exist_ok=True)
    total = 0
    for idx, page in enumerate(PAGES, 1):
        url = BASE + page + ".html"
        html = fetch(url)
        md = html_to_markdown(html)
        secs = split_sections(md)
        for j, (title, body) in enumerate(secs, 1):
            name = f"{idx:02d}_{page}_{j:02d}.md"  # 纯 ASCII 文件名，中文标题进正文
            header = f"# {title or page}\n\n"
            (DST / name).write_text(header + body, encoding="utf-8")
            total += 1
        print(f"[{idx:02d}/16] {page}: {len(secs)} 节")
        time.sleep(0.3)
    print(f"[python-tutorial] 共 {total} 份文档 -> {DST}")
    return total


if __name__ == "__main__":
    build()
