"""知识图谱的结构校验：节点、边、文件映射是否自洽。

用法：python scripts/build_kg.py
输出：概念/边数量、各课程覆盖、每个概念能解析出的语料文件数、异常清单。
"""
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from packages.rag.graph import get_kg


def main() -> int:
    kg = get_kg()
    nodes = kg.nodes
    print(f"图谱版本 {kg.version}：概念 {len(nodes)} 个")

    edges = sum(len(n.get("prereq", [])) for n in nodes.values())
    print(f"前置关系边 {edges} 条")
    print(f"课程分布：{dict(Counter(n['course'] for n in nodes.values()))}")

    problems: list[str] = []
    for cid, node in nodes.items():
        for pid in node.get("prereq", []):
            if pid not in nodes:
                problems.append(f"{cid} 的前置概念不存在：{pid}")
            elif nodes[pid]["course"] != node["course"]:
                problems.append(f"{cid} 与前置 {pid} 跨课程（{node['course']} vs {nodes[pid]['course']}）")
        if not node.get("aliases"):
            problems.append(f"{cid} 没有别名，无法被问题命中")
        files = kg.files_of(cid)
        if not files:
            problems.append(f"{cid} 没有解析到任何语料文件：{node.get('files')}")

    # 概念重复指向同一文件不算错，但统计一下重叠
    file_owner = Counter()
    for cid in nodes:
        for f in kg.files_of(cid):
            file_owner[f] += 1
    shared = {f: n for f, n in file_owner.items() if n > 1}
    print(f"被多个概念共用的文件 {len(shared)} 个（合理，如继承/迭代器同属 09_classes）")

    if problems:
        print(f"\n发现 {len(problems)} 个问题：")
        for p in problems:
            print("  -", p)
        return 1

    print("\n结构校验通过：所有前置边指向本课程内的概念，所有概念都能映射到语料文件。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
