"""混合检索：BM25 + 向量 → RRF 融合 → bge-reranker 重排。

四组消融实验对应这里的不同组合：
- ①纯向量      = retrieve.search
- ②纯 BM25     = bm25.get_bm25().search
- ③RRF 融合    = 向量 + BM25 融合，不重排
- ④融合+重排   = ③ 再过 reranker 取 Top-K
"""
from packages.rag.bm25 import get_bm25
from packages.rag.rerank import get_reranker
from packages.rag.retrieve import search as vector_search

DEFAULT_FUSION_K = 60
CANDIDATE_K = 20


def rrf_fusion(ranked_lists: list[list[dict]], k: int = DEFAULT_FUSION_K) -> list[dict]:
    """对多路排序结果做 RRF 融合，score = Σ 1/(k + rank)。

    输入每个列表已按相关性从高到低排好；返回按 RRF 分数降序的合并列表。
    """
    scores: dict[int, float] = {}
    items: dict[int, dict] = {}
    for lst in ranked_lists:
        for rank, item in enumerate(lst):
            iid = item["id"]
            items.setdefault(iid, item)
            scores[iid] = scores.get(iid, 0.0) + 1.0 / (k + rank + 1)
    merged = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
    return [{**items[iid], "score": s} for iid, s in merged]


def hybrid_search(
    query: str,
    top_k: int = 5,
    rerank: bool = True,
    fusion_k: int = DEFAULT_FUSION_K,
    candidate_k: int = CANDIDATE_K,
) -> list[dict]:
    """混合检索：向量 + BM25 → RRF → （可选）重排 → Top-K。"""
    vec = vector_search(query, top_k=candidate_k)
    bm25 = get_bm25().search(query, top_k=candidate_k)
    fused = rrf_fusion([vec, bm25], k=fusion_k)

    if rerank and fused:
        docs = [item["content"] for item in fused]
        rscores = get_reranker().score(query, docs)
        fused = [{**item, "score": s} for item, s in zip(fused, rscores)]
        fused.sort(key=lambda x: x["score"], reverse=True)

    return fused[:top_k]


def bm25_search(query: str, top_k: int = 5) -> list[dict]:
    """纯 BM25 检索（消融实验②）。"""
    return get_bm25().search(query, top_k=top_k)


def rrf_only_search(query: str, top_k: int = 5, fusion_k: int = DEFAULT_FUSION_K) -> list[dict]:
    """RRF 融合不重排（消融实验③）。"""
    vec = vector_search(query, top_k=CANDIDATE_K)
    bm25 = get_bm25().search(query, top_k=CANDIDATE_K)
    return rrf_fusion([vec, bm25], k=fusion_k)[:top_k]
