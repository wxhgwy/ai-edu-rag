# 并入 AI_EDU 主系统说明（v1.0-defense）

本文说明本仓库（RAG 知识库问答模块）如何并入 AI_EDU 主系统，供主系统维护者或后续同学按步骤接入。**截至 v1.0-defense，尚未与主系统做过真实合并或联调**，本文是接口契约、数据表结构与接入步骤的说明，不把未做的事写成已完成。

## 一、并入方式总览

| 方式 | 做法 | 适用场景 | 备注 |
| --- | --- | --- | --- |
| **A. 代码级并入（推荐）** | 把 `packages/`、`app/main.py` 的 5 个 router 与 `scripts/`、`resources/` 迁入主仓，主系统统一启动 FastAPI | 主系统也是 FastAPI + PostgreSQL | 目录名保持 `packages/rag` 即可，见第四、八节 |
| B. 服务级并入 | 本模块独立进程运行（8000 端口），主系统通过 HTTP 调 17 个接口 | 主系统技术栈不同或想快速试 | 需处理跨进程部署、CORS、鉴权 |
| C. 只取核心能力 | 只迁移 `packages/rag` 的检索/拒答/生成链路，UI 由主系统自己实现 | 主系统已有前端 | 接口层可参考 `*_api.py` |

并入边界：主系统**负责**用户登录、课程与权限、前端页面、统一大模型网关（可选）；本模块**负责**入库解析与切分、向量+BM25 混合检索、拒答与转导师工单、引用与落地性检查、教学护栏（考试时段/作业提示/代答拦截）、学生反馈、知识库管理与评测脚本。

## 二、目录与模块职责

| 路径 | 职责 | 并入时是否必需 |
| --- | --- | --- |
| `packages/common/config.py` | `.env` 配置（LLM、数据库、检索阈值、鉴权令牌、单价） | 必需（配置项与主系统合并，见第五节） |
| `packages/common/database.py` | SQLAlchemy Engine / Session / Base | 必需（主系统已有则换成主系统的 Session） |
| `packages/common/auth.py` | `require_mentor_token`：`X-Mentor-Token` 轻量令牌校验 | 可选（建议换成主系统鉴权依赖） |
| `packages/llm/client.py`、`usage.py` | 统一 LLM 调用层（OpenAI 兼容，`LLMClient.chat/chat_stream`）与 token 账本 | 必需（可替换为主系统 LLM 网关，保持接口一致） |
| `packages/rag/parser.py`、`chunker.py`、`embed.py`、`ingest.py` | 八类后缀解析（MD/TXT/PY/RST/PDF/DOCX/PPTX/IPYNB）、切分、bge-m3 向量化、增量入库 | 必需 |
| `packages/rag/bm25.py`、`retrieve.py`、`hybrid.py`、`rerank.py`、`graph.py`、`kg_meta.py` | BM25（内存索引）、pgvector 向量检索、带权 RRF 融合、可选重排、知识图谱约束 | 必需 |
| `packages/rag/ask.py`、`safety.py`、`guard.py`、`exam_store.py`、`packages/agents/asking.py`、`packages/tools/grounding.py` | 问答主链路、安全护栏（诱导拦截/代答检测）、考试时段与作业提示、追问澄清、逐句落地性检查 | 必需 |
| `packages/rag/api.py`、`ask_api.py`、`feedback_api.py`、`guard_api.py`、`kb_api.py`、`schemas.py`、`source_viewer.py` | 5 个路由模块（17 个操作）与请求/响应模型、引用原文定位页 | 按需（方式 A/B 必需） |
| `packages/rag/backfill.py`、`kb_admin.py`、`feedback.py`、`models.py` | 导师回灌、知识库管理、学生反馈、ORM 模型 | 必需 |
| `app/main.py` | FastAPI 入口：挂 `/health` 与 5 个 router | 方式 A 参考（主系统自己挂） |
| `app/gradio_app.py` | 三标签页演示界面（学生端/导师端/知识库管理） | 可选（主系统有前端可不要） |
| `resources/kg/kg.json` | 轻量课程知识图谱（45 概念 / 53 前置边） | 必需（图谱约束检索用；不启用可去掉） |
| `scripts/` | `init_db.py`、语料构建 `build_corpus.py`/`fetch_python_tutorial.py`、`ingest_corpus.py`、`backfill_meta.py`、`build_answer_keys.py`、`cost_report.py`、`measure_stream.py` | 必需（入库与运维） |
| `eval/`、`tests/` | 评测脚本/报告与 104 项测试 | 随仓保留，不影响主系统运行 |

## 三、依赖

- Python 3.11；`requirements.txt` 为精确版本。主系统若已有依赖，重点对齐：`fastapi`、`uvicorn`、`SQLAlchemy`、`psycopg2-binary`、`pgvector`、`pydantic` / `pydantic-settings`、`sentence-transformers`、`torch`（CPU 即可）、`rank-bm25`、`jieba`、`openai`，以及解析类 `pypdf`、`python-docx`、`python-pptx`。
- 数据库：PostgreSQL 16 + `pgvector` 扩展（版本 ≥0.5，`pgvector` Python 包 0.5.1）。
- 本地模型：bge-m3（必须，1024 维），bge-reranker-base（可选，默认关闭）。模型权重不入库，路径见 README 第 3 步。
- 大模型：任一 OpenAI 兼容接口；当前配置 `qwen3.7-flash`（`.env` 三项：`LLM_BASE_URL`/`LLM_MODEL`/`DASHSCOPE_API_KEY`）。

## 四、数据库表与初始化

`scripts/init_db.py` 执行 `CREATE EXTENSION IF NOT EXISTS vector` 与 `Base.metadata.create_all`。主系统并入时建议：**放入独立 schema（如 `rag`）或保留原表名**，并用主系统的迁移工具（Alembic）接管建表，避免 `create_all` 与主库表冲突。

### 4.1 `chunks`（知识库分块）

| 列 | 类型 | 说明 |
| --- | --- | --- |
| `id` | BIGINT PK 自增 | 文本块编号，引用 `[n]` 映射的 `chunk_id` |
| `content` | TEXT NOT NULL | 切分后的正文（约 400 字，含重叠） |
| `meta` | JSONB NOT NULL | 元数据，见下表 |
| `embedding` | vector(1024) NULL | bge-m3 向量，允许为空（先入库后补向量） |

`meta` 常用键：`path`（语料相对路径，回灌为 `ticket://<id>`）、`source_file`（来源文件名，回灌为 `导师答疑-工单<id>`）、`course`（课程名，回灌为 `导师答疑`）、`page`（页码/幻灯片页，Markdown 为 1）、`kp_code`（课程知识图谱知识点代码，可为空列表）、`hash`（文件内容哈希，用于增量跳过）、`embed_model`（`bge-m3`）、`embed_version`（`master`）。

### 4.2 `tickets`（转导师工单）

| 列 | 类型 | 说明 |
| --- | --- | --- |
| `id` | BIGINT PK 自增 | 工单号 |
| `question` | TEXT NOT NULL | 学生问题 |
| `answer` | TEXT NULL | 导师作答，未答为空 |
| `status` | VARCHAR(20) NOT NULL | `pending` 待作答 / `answered` 已作答 / `closed` 已回灌关闭 |
| `scene` | VARCHAR(20) NULL | `concept` 概念答疑 / `homework` 作业求解 |
| `created_at` | TIMESTAMP NOT NULL | 默认 `now()` |

回灌：`POST /tickets/{id}/backfill` 把“问：…\n答：…”作为 1 条 `chunk` 写入 `chunks` 并把工单置 `closed`；`source_file` 形如 `导师答疑-工单<id>`，`course` 为 `导师答疑`，会以“导师答疑”课程出现在文档清单里，可按需在检索时排除。

### 4.3 文件型与进程内数据（非数据库）

| 数据 | 位置 | 说明 |
| --- | --- | --- |
| 学生反馈 | `data/feedback.jsonl` | 追加写入，主系统多实例部署时需改为数据库表或对象存储 |
| 考试时段配置 | `data/exam_windows.json` | `GET/PUT /guard/exam` 与 `POST /guard/exam/clear` 读写；多实例时建议改存数据库 |
| BM25 索引 | 进程内内存 | 启动时从 `chunks` 全量构建；入库/删除/回灌后需 `POST /kb/reindex` 重建；**多 worker 启动时每个进程各自一份**，变更后要通知全部进程或用定时重建 |
| token 账本 `UsageLedger` | 进程内内存 | 重启清零，只用于界面展示与统计脚本；持久统计请读 `eval/cost_report.json` 或自行落库 |

## 五、配置项（`.env` 与 `packages/common/config.py`）

主系统合并时把这 20 项并入主配置（或保留独立 `Settings`）：

| 配置键 | 默认值 | 说明 |
| --- | --- | --- |
| `LLM_BASE_URL` | DashScope 兼容地址 | OpenAI 兼容接口地址 |
| `LLM_MODEL` | `qwen3.7-flash` | 模型名 |
| `DASHSCOPE_API_KEY` | 空 | 接口 Key（主系统若统一网关，此项可去掉，改 `LLMClient` 注入） |
| `DB_HOST` / `DB_PORT` / `DB_NAME` / `DB_USER` / `DB_PASSWORD` | `127.0.0.1` / `5432` / `edu_rag` / `postgres` / `postgres` | 与 `docker-compose.yml` 一致 |
| `MENTOR_TOKEN` | 空（不校验） | 管理接口令牌，非完整认证 |
| `LLM_DISABLE_THINKING` | `true` | 关闭思考模式（首字延迟关键） |
| `RAG_REJECT_VECTOR_THRESHOLD` | `0.57` | 向量口径拒答阈值（默认未开重排时生效） |
| `RAG_REJECT_THRESHOLD` | `0.35` | 开启重排后按重排分数拒答 |
| `RAG_SUPPORT_THRESHOLD` | `0.65` | 逐句落地性检查阈值 |
| `RAG_CHECK_SUPPORT` | `true` | 是否做落地性检查 |
| `RAG_COURSE_FILTER` | `true` | 识别出课程时限定本课程检索 |
| `RAG_RERANK` | `false` | 是否启用重排（实测不涨精度且 +6.5s，默认关） |
| `RAG_RERANK_CANDIDATES` | `20` | 重排候选数 |
| `RAG_CLARIFY_ENABLED` | `true` | 信息不足时先追问澄清 |
| `LLM_PRICE_IN_PER_M` / `LLM_PRICE_OUT_PER_M` | `0` | 单价（元/百万 token），0 表示只统计 token |
| `BGE_M3_PATH` / `BGE_RERANKER_PATH` | 空（用默认缓存路径） | 模型目录覆盖 |

## 六、接口清单（13 个路径 / 17 个操作）

统一前缀按应用直接挂载（无全局 `/api` 前缀）；请求/响应模型见 `packages/rag/schemas.py` 与各 `*_api.py`。「鉴权」指 `MENTOR_TOKEN` 为空时不校验、非空时需 `X-Mentor-Token`。

| # | 方法 | 路径 | 鉴权 | 请求 | 响应 | 说明 / 主系统接入点 |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | GET | `/health` | 无 | — | `{status:"ok"}` | 数据库连通检查；与主系统健康检查合并 |
| 2 | POST | `/ask` | 无 | `{question, scene=concept|homework, hint_level=1..3}` | `{answer, citations[{chunk_id,source_file,course,content}], rejected, ticket_id, low_support[], clarify}` | 主入口：学生提问 → 护栏 → 澄清 → 检索 → 拒答/生成 → 引用；`rejected=true` 时已自动建工单并返回 `ticket_id` |
| 3 | POST | `/ask/stream` | 无 | 同上 | SSE：`data: {json}`，`type` 为 `meta`（先给引用）/`delta`（增量文本）/`replace`（终稿）/`done` | 学生端流式；主系统前端用 EventSource 或 fetch reader |
| 4 | POST | `/tickets` | 无 | `{question, scene?}` | 工单对象 | 学生主动提问转工单（非拒答场景） |
| 5 | GET | `/tickets` | 无 | `?status=pending|answered|closed` | 工单列表（按创建时间倒序） | 导师端工单队列 |
| 6 | POST | `/tickets/{id}/answer` | 令牌 | `{answer}` | 工单对象（`status=answered`） | 导师作答；主系统换成教师角色鉴权 |
| 7 | POST | `/tickets/{id}/backfill` | 令牌 | — | `{ticket_id, chunks_added}` | 一键回灌知识库，工单 `closed`，自动重建 BM25 |
| 8 | POST | `/feedback` | 无 | `{question, answer, vote:up|down, scene?, comment?}` | 反馈记录 | 学生点赞/点踩，追加 `data/feedback.jsonl` |
| 9 | GET | `/feedback` | 无 | `?limit=1..500`（默认 50） | `{stats:{...}, items:[...]}` | 导师端查看反馈统计与最近记录；含学生答案文本，接入主系统时注意脱敏 |
| 10 | GET | `/kb/stats` | 无 | — | `{documents, chunks, courses[]}` | 知识库概览 |
| 11 | GET | `/kb/documents` | 无 | — | `[{source_file, course, path, hash, doc_version, chunks}]` | 按来源文件聚合的文档清单 |
| 12 | DELETE | `/kb/documents?source_file=` | 令牌 | query `source_file` | `{deleted, ...}` | 删除一份文档全部分块并重建 BM25；`source_file` 不存在返回 404 |
| 13 | POST | `/kb/reindex` | 令牌 | — | 重建结果（文本块数） | 重建内存 BM25 索引 |
| 14 | GET | `/kb/source?chunk_id=` | 无 | query `chunk_id` | HTML 页面 | 引用跳转页：展示原文并 `<mark>` 高亮被引文本块；`chunk_id` 不存在 404；需要 `data/raw/` 或语料原文可读 |
| 15 | GET | `/guard/exam` | 无 | — | `{active, now, windows[{start,end}]}` | 查询考试时段与当前是否关闭问答 |
| 16 | PUT | `/guard/exam` | 令牌 | `{windows:[{start,end}]}`（ISO 本地时间） | 同 GET 的快照 | 整体替换考试时段，落盘 `data/exam_windows.json` |
| 17 | POST | `/guard/exam/clear` | 令牌 | — | 快照 | 清除全部考试时段 |

> 路由前缀：`/ask`、`/tickets`、`/feedback`、`/kb`、`/guard` 分别定义在 `ask_api.py`、`api.py`、`feedback_api.py`、`kb_api.py`、`guard_api.py`，`app/main.py` 用 `include_router` 挂载。主系统若有全局 `/api` 前缀，可在 `include_router(..., prefix="/api")` 统一加，但需同步前端请求路径与 Gradio 界面里的默认地址。

## 七、问答主链路（接入时需要知道的顺序）

`POST /ask`（`packages/rag/ask.py::answer`）：

1. **护栏** `guard.check_guard`：输入层规则拦截套取提示词/密钥/越狱（60 条全部拦截）、作业代写请求分流为提示等级、考试时段关闭问答。
2. **澄清追问** `agents.asking.should_clarify_for_ask`：去空白标点后 ≤8 字且信息不足的问题先追问，不检索、不调模型（`clarify=true`）。
3. **混合检索** `retrieve`：课程识别 + 课程过滤 → 向量 Top-K 与 BM25 Top-K → 带权 RRF（2:1，k=10）→ 可选重排。
4. **拒答**：未开重排时 Top-5 最高向量余弦 < `0.57`（`RAG_REJECT_VECTOR_THRESHOLD`）判拒答，自动写入 `tickets` 并返回 `ticket_id`；开重排时看 `0.35`（`RAG_REJECT_THRESHOLD`）。
5. **生成与引用**：提示词要求句末标 `[n]`，解析 `[n]` 映射回 `chunk_id / source_file / course / content`；容错 `[n1]` 写法；输出侧 `safety.scrub_answer` 二次防泄露。
6. **落地性检查** `tools.grounding.check_support`：逐句与引用文本块算 bge-m3 余弦，低于 `0.65` 记入 `low_support` 供界面标黄。

## 八、并入步骤（方式 A）

1. **迁代码**：复制 `packages/`（保留 `packages.rag` 包名）、`resources/kg/kg.json`、`scripts/`；把 `app/main.py` 的 5 行 `include_router` 与 `/health` 参考合入主系统入口；`app/gradio_app.py` 按需保留为演示/调试工具。
2. **并依赖**：把 `requirements.txt` 中缺少的包加入主系统环境（重点：`pgvector`、`sentence-transformers`、`rank-bm25`、`jieba`、`pypdf`、`python-docx`、`python-pptx`、`openai`）。
3. **并配置**：按第五节把配置项加入主系统配置；`LLMClient` 若走主系统网关，改 `packages/llm/client.py` 的构造或注入，保持 `chat/chat_stream` 签名。
4. **并数据库**：主库 `CREATE EXTENSION IF NOT EXISTS vector`；用主系统迁移工具建 `chunks`、`tickets`（参考第四节字段）；把 `packages/common/database.py` 的 Engine/Session 换为主系统的（`get_db` 依赖注入）。若主系统表名冲突，给两表加前缀/换 schema，并同步 `models.py` 的 `__tablename__`。
5. **换鉴权**：把 `require_mentor_token` 依赖替换为主系统的教师/管理员鉴权（保留 6 个写接口的依赖位置）。
6. **灌语料**：按 `docs/CORPUS.md` 准备主系统自有课程资料，调用 `parser/ingest`（或 `scripts/ingest_corpus.py`）入库；语料来源与课程名不同时，课程识别词表在 `packages/agents/asking.py`、知识图谱在 `resources/kg/kg.json`，按需替换。
7. **验证**：`pytest`（合入后至少保留本模块 104 项测试）、`/health`、学生端问答一次、拒答转工单一次、导师作答+回灌一次、引用定位页打开一次；接口鉴权打开后验证无令牌 401、带令牌 200。
8. **回滚**：本模块只新增 `packages/` 目录与两张表、一组路由，不回改主系统既有表与路由；撤掉 `include_router` 与两张表即可回滚。

## 九、风险与未验证项

1. **未做真实联调**：以上为代码结构、接口与数据契约的说明；主系统仓库未在本机，未实际合并、未做端到端联调、未测主系统鉴权与登录打通。
2. **多实例/多 worker**：BM25 索引、`UsageLedger` 在进程内，`feedback.jsonl` 与 `exam_windows.json` 在本地文件；多进程部署时 BM25 变更不同步、文件写入需加锁或改存数据库/对象存储，单机单进程演示无此问题。
3. **鉴权强度**：`MENTOR_TOKEN` 只是轻量共享令牌，不等于用户登录/角色权限；并入主系统必须替换成主系统鉴权。
4. **DB 表隔离**：`chunks`、`tickets` 是通用表名，与主系统同库时可能重名，建议 schema 隔离或改名。
5. **数据合规**：现有语料为 4 类公开资料（许可证见 `docs/CORPUS.md`），不得直接替换为主系统内部未授权讲义；回灌的 `导师答疑` 课程会出现在检索候选里，主系统若不需要可加过滤。
6. **模型与成本**：默认 qwen3.7-flash 为外部兼容网关，生产并入需确认主系统统一网关的限流与计费；当前单价未配置，只统计 token。
7. **Gradio 界面**：`app/gradio_app.py` 是单机演示界面（无登录），并入后建议由主系统前端调用接口，Gradio 仅作调试。

## 十、验收清单（并入后逐项打勾）

- [ ] `/health` 正常，17 个操作在主系统 `/docs` 可见（或按主系统前缀）
- [ ] 学生提问：正常题返回 `citations`；资料不足题 `rejected=true` 且生成 `ticket_id`
- [ ] 导师作答 → 回灌：`tickets.status=closed`，`chunks` 多 1 条，`source_file=导师答疑-工单<id>`
- [ ] 引用原文定位：`/kb/source?chunk_id=` 可打开并高亮
- [ ] 学生反馈：`POST /feedback` 写入，`GET /feedback` 可见
- [ ] 知识库管理：统计/清单/删除/重建索引可用（带主系统鉴权）
- [ ] 考试时段：`PUT /guard/exam` 后问答被关闭，`clear` 后恢复
- [ ] 测试：本模块测试全部通过（无 DB/模型按自动跳过规则）
- [ ] 鉴权替换：6 个写接口无主系统令牌时被拒绝
