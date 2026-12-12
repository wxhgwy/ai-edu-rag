"""轻量课程知识图谱：概念节点 + 前置知识点边，用于检索时的概念约束召回。

图谱存在 data/kg/kg.json（人工整理的轻量结构，不依赖任何大模型抽取）：

- 节点：概念（名称 + 别名 + 所属课程 + 对应语料文件，支持精确文件名与前缀）
- 边：prereq，表示「A 的前置知识点是 B」，用来在提问命中 A 时把 B 的资料一并纳入候选

graph_search = 三路召回：
  ① 全库向量检索（保底，防概念没覆盖）
  ② 全库 BM25（保底）
  ③ 仅在图谱命中概念及其前置概念的语料文件内做向量检索（图谱约束路）
→ RRF 融合 → 重排 → Top-K。未命中任何概念时退化为普通混合检索。
"""
import json
import os
from functools import lru_cache
from pathlib import Path

from sqlalchemy import select

from packages.common.database import SessionLocal
from packages.rag.bm25 import get_bm25
from packages.rag.hybrid import CANDIDATE_K, DEFAULT_FUSION_K, hybrid_search, rrf_fusion
from packages.rag.models import Chunk
from packages.rag.rerank import get_reranker
from packages.rag.retrieve import search as vector_search

ROOT = Path(__file__).resolve().parent.parent.parent
KG_PATH = Path(os.environ.get("KG_PATH", ROOT / "resources" / "kg" / "kg.json"))


class KnowledgeGraph:
    def __init__(self, path: Path = KG_PATH) -> None:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        self.version: str = data.get("version", "")
        self.nodes: dict[str, dict] = {c["id"]: c for c in data["concepts"]}
        self._files_cache: dict[str, list[str]] = {}

    # ---------- 文件解析 ----------
    @lru_cache(maxsize=1)
    def all_source_files(self) -> set[str]:
        """库里实际存在的来源文件名（用于把 prefix: 展开成真实文件名）。"""
        with SessionLocal() as db:
            rows = db.execute(select(Chunk.meta["source_file"].astext).distinct()).all()
        return {r[0] for r in rows if r[0]}

    def files_of(self, concept_id: str) -> list[str]:
        if concept_id in self._files_cache:
            return self._files_cache[concept_id]
        node = self.nodes[concept_id]
        known = self.all_source_files()
        files: list[str] = []
        for pattern in node.get("files", []):
            if pattern.startswith("prefix:"):
                prefix = pattern[len("prefix:"):]
                files.extend(f for f in known if f.startswith(prefix))
            elif pattern.startswith("exact:"):
                name = pattern[len("exact:"):]
                if name in known:
                    files.append(name)
            elif pattern in known:
                files.append(pattern)
        files = sorted(set(files))
        self._files_cache[concept_id] = files
        return files

    # ---------- 概念识别 ----------
    def match(self, query: str) -> list[str]:
        """按别名在问题里做包含匹配，长别名优先（「二叉搜索树」不应被「树」抢走）。"""
        lowered = query.lower()
        hits: list[tuple[int, str]] = []
        for cid, node in self.nodes.items():
            for alias in node.get("aliases", []):
                if alias.lower() and alias.lower() in lowered:
                    hits.append((len(alias), cid))
                    break
        hits.sort(reverse=True)
        return [cid for _, cid in hits]

    def prereqs_of(self, concept_id: str, depth: int = 1) -> list[str]:
        """取前置知识点（默认一层，够「轻量」且不引入噪声）。"""
        result: list[str] = []
        frontier = [concept_id]
        for _ in range(depth):
            nxt: list[str] = []
            for cid in frontier:
                for pid in self.nodes[cid].get("prereq", []):
                    if pid in self.nodes and pid not in result:
                        result.append(pid)
                        nxt.append(pid)
            frontier = nxt
        return result

    def expand(self, query: str) -> dict:
        """返回 {matched, prereqs, chain, files}：命中的概念及其前置概念，以及对应语料文件。"""
        matched = self.match(query)
        prereqs: list[str] = []
        for cid in matched:
            for pid in self.prereqs_of(cid):
                if pid not in prereqs:
                    prereqs.append(pid)
        chain = matched + prereqs
        files: list[str] = []
        for cid in chain:
            files.extend(self.files_of(cid))
        return {
            "matched": matched,
            "prereqs": prereqs,
            "chain": chain,
            "files": sorted(set(files)),
        }


@lru_cache
def get_kg() -> KnowledgeGraph:
    return KnowledgeGraph()


def graph_search(
    query: str,
    top_k: int = 5,
    rerank: bool = True,
    fusion_k: int = DEFAULT_FUSION_K,
    candidate_k: int = CANDIDATE_K,
    course: str | None = None,
) -> list[dict]:
    """图谱约束的三路混合检索；未命中概念时等价于普通混合检索。"""
    kg = get_kg()
    expansion = kg.expand(query)
    if not expansion["files"]:
        return hybrid_search(
            query, top_k=top_k, rerank=rerank, fusion_k=fusion_k, candidate_k=candidate_k, course=course
        )

    vec_all = vector_search(query, top_k=candidate_k, course=course)
    bm25_all = get_bm25().search(query, top_k=candidate_k, course=course)
    vec_kg = vector_search(query, top_k=candidate_k, files=expansion["files"], course=course)

    # 三路都是「语义 + 词面」的组合：两路向量给 2 倍权重，BM25 给 1 倍
    fused = rrf_fusion([vec_all, bm25_all, vec_kg], k=fusion_k, weights=[2.0, 1.0, 2.0])

    if rerank and fused:
        docs = [item["content"] for item in fused]
        rscores = get_reranker().score(query, docs)
        fused = [{**item, "score": s} for item, s in zip(fused, rscores)]
        fused.sort(key=lambda x: x["score"], reverse=True)

    for item in fused:
        item["kg_chain"] = expansion["chain"]
    return fused[:top_k]


if __name__ == "__main__":
    import sys

    q = sys.argv[1] if len(sys.argv) > 1 else "为什么快速排序要先划分再递归"
    kg = get_kg()
    ex = kg.expand(q)
    print(f"命中概念: {ex['matched']}  前置: {ex['prereqs']}  约束文件 {len(ex['files'])} 个")
    for r in graph_search(q, top_k=5):
        print(f"[{r['score']:.4f}] {r['meta'].get('source_file')} | {r['content'][:60]}")
