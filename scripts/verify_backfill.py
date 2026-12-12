"""回灌闭环验证：拒答工单 → 导师作答 → 回灌 → 再问能答上（不入 git）。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from packages.common.database import SessionLocal
from packages.rag.ask import answer
from packages.rag.backfill import backfill_ticket
from packages.rag.models import Ticket

Q = "汇编语言怎么写 hello world？"

# 1. 找到刚才拒答生成的工单（pending 且问题匹配）
with SessionLocal() as db:
    t = db.query(Ticket).filter(Ticket.question == Q, Ticket.status == "pending").order_by(Ticket.id.desc()).first()
    assert t is not None, "没找到拒答工单"
    tid = t.id
print(f"工单 id={tid}")

# 2. 导师作答
with SessionLocal() as db:
    t = db.get(Ticket, tid)
    t.answer = "汇编是低级语言，x86 下用 mov 配合 int 0x80 系统调用输出 hello world，具体写法取决于汇编器与平台。"
    t.status = "answered"
    db.commit()
print("已作答")

# 3. 回灌
result = backfill_ticket(tid)
print(f"回灌: {result}")

# 4. 再问（应不再拒答，且答案含回灌内容）
r = answer(Q, scene="concept")
print(f"rejected={r['rejected']}")
print(f"answer: {r['answer'][:120]}")
print(f"citations: {len(r['citations'])} 条")
for c in r["citations"]:
    print(f"  - {c['source_file']} | {c['content'][:45]}")
