"""问答端到端验证：拒答转工单 + 普通题引用生成（不入 git）。"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from packages.rag.ask import answer

print("=== 1. 拒答题（应拒答 + 写工单，不调 LLM）===")
t0 = time.time()
r = answer("汇编语言怎么写 hello world？", scene="concept")
print(f"rejected={r['rejected']}  ticket_id={r['ticket_id']}  耗时 {time.time()-t0:.1f}s")
print(f"answer: {r['answer'][:60]}")

print("\n=== 2. 普通题（应生成带引用回答，调云端 LLM）===")
t0 = time.time()
r2 = answer("什么是快速排序？", scene="concept")
print(f"rejected={r2['rejected']}  耗时 {time.time()-t0:.1f}s")
print(f"answer: {r2['answer'][:120]}")
print(f"citations: {len(r2['citations'])} 条")
for c in r2["citations"]:
    print(f"  - [{c['chunk_id']}] {c['source_file']} | {c['content'][:40]}")
