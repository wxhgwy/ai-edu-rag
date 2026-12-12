"""评测集出处体检：检查标注文件是否存在，并检索 Top-5 看标注是否对得上。

用法：
    python scripts/verify_eval_set.py eval/eval_hard.json
    python scripts/verify_eval_set.py eval/eval_set.json
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from packages.rag.retrieve import search as vector_search

RAW = ROOT / "data" / "raw"


def expected_of(item: dict) -> list[str]:
    if item.get("sources"):
        return list(item["sources"])
    if item.get("source"):
        return [item["source"]]
    return []


def title_of(course: str, filename: str) -> str:
    path = RAW / course / filename
    if not path.exists():
        return "<缺失>"
    with open(path, encoding="utf-8") as fh:
        return fh.readline().strip().lstrip("# ")


def main() -> int:
    path = Path(sys.argv[1] if len(sys.argv) > 1 else ROOT / "eval" / "eval_hard.json")
    data = json.load(open(path, encoding="utf-8"))
    items = data["items"] if isinstance(data, dict) else data

    bad_files = 0
    miss = 0
    for item in items:
        if item.get("is_reject"):
            continue
        exp = expected_of(item)
        for f in exp:
            if not (RAW / item["course"] / f).exists():
                print(f"[缺文件] {item['id']} {item['course']} / {f}")
                bad_files += 1
        top = vector_search(item["question"], top_k=5)
        files = [r["meta"].get("source_file") for r in top]
        hit = any(f in files for f in exp)
        if not hit:
            miss += 1
        flag = "OK " if hit else "缺口"
        print(f"\n{flag} {item['id']} 期望位次={next((i + 1 for i, f in enumerate(files) if f in exp), None)}：{item['question'][:42]}")
        print(f"      期望：{exp}")
        for i, r in enumerate(top):
            f = r["meta"].get("source_file")
            print(f"      {i + 1}. {f} ｜ {title_of(item['course'], f)[:40]}")

    print(f"\n汇总：标注文件缺失 {bad_files} 处；Top-5 未命中 {miss}/{sum(1 for x in items if not x.get('is_reject'))} 题")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
