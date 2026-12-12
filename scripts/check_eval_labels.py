"""评测集出处自检：用最长公共子串衡量「问题与标注文件的文本接近度」。

字面覆盖率容易被中文分词切碎（「数组在头/部插入元/素」），改用最长公共子串更稳：
如果问题里有一段 ≥6 字的连续表述能在标注文件里原样找到，基本可以确认这条标注不是凭空写的。
低于阈值的条目打印出来，供人工逐条复核（不改标注，只提示）。
"""
import json
from difflib import SequenceMatcher
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
MIN_LCS = 6


def main() -> None:
    eval_set = json.load(open(ROOT / "eval" / "eval_set.json", encoding="utf-8"))
    flagged = 0
    for x in eval_set:
        if x.get("is_reject"):
            continue
        path = RAW / x["course"] / x["source"]
        content = path.read_text(encoding="utf-8")
        m = SequenceMatcher(None, x["question"], content, autojunk=False)
        block = m.find_longest_match(0, len(x["question"]), 0, len(content))
        lcs = x["question"][block.a : block.a + block.size]
        if block.size < MIN_LCS:
            flagged += 1
            print(f"{x['id']:>2} 最长公共子串 {block.size} 字：{lcs!r}")
            print(f"    问题：{x['question']}")
            print(f"    标注：{x['course']} / {x['source']}")
    print(f"\n低于 {MIN_LCS} 字阈值：{flagged} 条；其余标注都有原文片段支撑。")


if __name__ == "__main__":
    main()
