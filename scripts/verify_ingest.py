"""入库 + 检索 端到端验证脚本（不入 git，验证用）。"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from packages.rag.ingest import RAW_DIR, ingest_file
from packages.rag.retrieve import search

files = {
    "Python程序设计.md": "Python程序设计",
    "数据结构与算法.md": "数据结构与算法",
    "计算机网络.md": "计算机网络",
}

print("=== 首次入库 ===")
for name, course in files.items():
    t0 = time.time()
    n, updated = ingest_file(RAW_DIR / name, course)
    print(f"[{course}] {name}: {n} chunks, updated={updated}, {time.time()-t0:.1f}s")

print("\n=== 增量复跑（应跳过） ===")
n2, upd2 = ingest_file(RAW_DIR / "Python程序设计.md", "Python程序设计")
print(f"Python 复跑: {n2} chunks, updated={upd2}")

print("\n=== 检索验证 ===")
for q in ["什么是快速排序", "TCP三次握手的过程", "Python列表和元组的区别"]:
    rs = search(q, top_k=3)
    print(f"\nQ: {q}")
    for r in rs:
        print(f"  [{r['score']:.4f}] {r['meta'].get('source_file')} | {r['content'][:45]}")
