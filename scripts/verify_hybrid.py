"""混合检索四组消融验证脚本（不入 git）。"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from packages.rag.hybrid import bm25_search, hybrid_search, rrf_only_search
from packages.rag.retrieve import search as vector_search

QUERIES = ["什么是快速排序", "TCP三次握手的过程", "Python列表和元组的区别"]


def show(tag, results):
    print(f"\n[{tag}]")
    for r in results:
        print(f"  [{r['score']:.4f}] {r['meta'].get('source_file')} | {r['content'][:40]}")


for q in QUERIES:
    print(f"\n{'='*50}\nQ: {q}")

    t0 = time.time()
    v = vector_search(q, top_k=5)
    print(f"  (纯向量 {time.time()-t0:.2f}s)")
    show("①纯向量", v)

    t0 = time.time()
    b = bm25_search(q, top_k=5)
    print(f"  (纯BM25 {time.time()-t0:.2f}s)")
    show("②纯BM25", b)

    t0 = time.time()
    r = rrf_only_search(q, top_k=5)
    print(f"  (RRF {time.time()-t0:.2f}s)")
    show("③RRF融合", r)

    t0 = time.time()
    h = hybrid_search(q, top_k=5, rerank=True)
    print(f"  (融合+重排 {time.time()-t0:.2f}s)")
    show("④融合+重排", h)
