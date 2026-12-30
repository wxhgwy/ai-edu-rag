# AI_EDU 教学智能体 · RAG 知识库问答模块

面向《Python 程序设计》《数据结构与算法》《计算机网络》等课程的 RAG 问答模块：学生提问 → 检索课程知识库 → 有依据作答，无依据拒答并转导师工单，导师作答后可一键回灌知识库。

本项目为本科毕业设计，模块化组织在 `packages/` 下，便于后续并入 AI_EDU 主仓。

> 交付版：标签 **`v1.0-defense`** 固定在提交 `146c44a`（2026-12-28 答辩候选快照，不随 main 移动）；之后的修改在 main，论文、PPT 与演示口径冻结后另打 **`v1.1-defense`** 指向当时的 main。复现步骤与预期结果见 [REPRODUCE.md](REPRODUCE.md)；并入 AI_EDU 主系统的接口清单、数据表与接入步骤见 [docs/INTEGRATION.md](docs/INTEGRATION.md)。

## 快速开始（先看这里）

要求：Python 3.11、PostgreSQL 16 + pgvector（可用仓库自带 `docker-compose.yml` 一键启动）。虚拟环境建在仓库根目录 `venv/`；`start.bat`、`check.bat` 会优先使用仓库内 `venv`，其次是 `.venv`，最后才回退到仓库上一级的 `..\venv`。

### 第 1 步：启动数据库（PostgreSQL 16 + pgvector）

- **方式 A：Docker（新机器推荐）**：装好 Docker Desktop 后在仓库根目录执行 `docker compose up -d db`。容器使用 `pgvector/pgvector:pg16` 镜像，库名 `edu_rag`、用户 `postgres`、密码 `postgres`、端口 5432，与 `.env.example` 的默认值一致。
- **方式 B：本机已装 PostgreSQL 16 + pgvector**：确认服务在运行（PowerShell：`Get-Service postgresql-x64-16` 为 `Running`，否则管理员执行 `Start-Service postgresql-x64-16`），并在 `.env` 里填自己的数据库密码。
- 如果本机 5432 端口已被其他服务占用，改用 Docker 时把 `docker-compose.yml` 的端口映射改成 `"5433:5432"`，同时把 `.env` 的 `DB_PORT` 改为 `5433`。

### 第 2 步：创建虚拟环境并安装依赖

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env      # 填入自己的 DASHSCOPE_API_KEY 或改用其他 OpenAI 兼容服务
```

### 第 3 步：下载本地模型（仅首次，约 2GB）

默认从 ModelScope 缓存读取 bge-m3（`~/.cache/modelscope/models/BAAI--bge-m3/snapshots/master`），用下面的命令下到该路径：

```powershell
.\venv\Scripts\modelscope.exe download BAAI/bge-m3 --local-dir "$env:USERPROFILE\.cache\modelscope\models\BAAI--bge-m3\snapshots\master"
```

模型放在其他目录时，设置**系统/进程环境变量** `BGE_M3_PATH=<模型目录>` 后再启动脚本或 pytest（`packages/rag/embed.py` 与 `tests/conftest.py` 直接读环境变量，写在 `.env` 里不生效）。重排默认关闭，需要启用时再下载 `BAAI/bge-reranker-base`（放到 `...\BAAI--bge-reranker-base\snapshots\master`，或设置 `BGE_RERANKER_PATH`）。

### 第 4 步：初始化数据库并入库语料

```powershell
.\venv\Scripts\python.exe scripts\init_db.py
```

语料原文不随仓库分发，按 [docs/CORPUS.md](docs/CORPUS.md) 拉取公开资料并入库（CPU 上约 10~20 分钟）：

```powershell
git clone --depth 1 https://github.com/krahets/hello-algo.git data/_sources/hello-algo
git clone --depth 1 https://github.com/cworld1/cn-learning.git data/_sources/cn-learning
git clone --depth 1 https://github.com/fastapi/full-stack-fastapi-template.git data/_sources/fastapi-template
.\venv\Scripts\python.exe scripts\build_corpus.py
.\venv\Scripts\python.exe scripts\fetch_python_tutorial.py
.\venv\Scripts\python.exe scripts\ingest_corpus.py
```

完成后数据库中有 338 份文档、1779 个文本块（源仓库更新时数字可能略有出入，完整测试要求 `chunks >= 1700`）。

### 第 5 步：启动系统

**Windows 一键启动**：双击仓库根目录 `start.bat`（优先用仓库内 `venv`，找不到会打印创建命令并退出；启动前检查 5432 端口监听）。脚本会打开“后端 8000”和“界面 7860”两个窗口，并自动打开 `http://127.0.0.1:7860`。接口文档在 `http://127.0.0.1:8000/docs`，健康检查在 `http://127.0.0.1:8000/health`。两个命令行窗口保持打开。

**手动启动（两个 PowerShell 窗口）**：

```powershell
# 窗口 A（后端）
.\venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
# 窗口 B（界面）
.\venv\Scripts\python.exe -m app.gradio_app
```

等窗口出现 `Application startup complete` 和 `Running on local URL` 后再打开 `http://127.0.0.1:7860`。第一次提问可能有 20 到 40 秒冷启动，演示前先问一句“栈和队列的区别是什么？”预热。

### 第 6 步：运行测试

```powershell
.\check.bat -q                                   # 等价于 pytest --cov=packages
.\venv\Scripts\python.exe -m pytest -q          # 或直接跑 pytest
```

测试按依赖分三类，`pytest` 会自动检测：缺少数据库或模型时**跳过**对应测试并给出原因，纯单元/接口测试照常执行；设置环境变量 `RAG_TEST_STRICT=1` 可关闭自动跳过、按真实失败处理。

| 类别 | 需要的环境 | 用例数 | 涉及测试 |
| --- | --- | --- | --- |
| 纯单元 / 接口 | 无 | 72 | `test_smoke`、`test_artifacts`、`test_ask`（除 1 项流式用例外）、`test_asking`、`test_chunker`、`test_clarify`、`test_exam_api`、`test_feedback`、`test_guard`、`test_hybrid`、`test_parser`、`test_parser_formats`、`test_safety`、`test_usage`、`test_metadata` 的 2 项 |
| 仅需数据库 | 已初始化并入库 338 份语料 | 22 | `test_bm25`、`test_kb_admin`、`test_source_view`、`test_tickets`、`test_graph` 的 5 项、`test_metadata` 的 1 项 |
| 需要模型 | 本地 bge-m3 | 7 | `test_grounding` 6 项 + `test_ask` 1 项流式用例 |
| 数据库 + 模型 | 以上两者 | 3 | `test_ingest` 2 项、`test_graph` 1 项 |

- 无数据库、无模型：**72 passed, 32 skipped**（约 6 秒；本机实测）。
- 数据库与模型就绪：**104 passed，核心包覆盖率 85%**（1287 条语句 / 192 条未覆盖，`pytest --cov=packages`）；2026-12-30 在干净克隆 + 独立 venv/模型/数据库的隔离环境复现同样 **104 passed（56.45s）**。
- 只想跑不依赖数据库与模型的用例：`pytest -m "not db and not model"`。

**Docker / CI 验证**：仓库自带最小工作流 `.github/workflows/docker-db-offline-tests.yml`，在 GitHub Actions 的 Ubuntu runner 上实跑 `docker compose up -d db`（`pgvector/pgvector:pg16`，健康检查 `healthy`）→ `scripts/init_db.py`（创建 `vector` 扩展与数据表）→ `pytest -m "not db and not model"`（72 项离线单元/接口测试）。2026-12-29 首次运行全步骤绿色（提交 `92cbbaf`，run 52413967108），记录见 [docs/CI-Docker验证记录.md](docs/CI-Docker验证记录.md)。CI 为空库且无 bge-m3；下载模型 + 入库 + 104 项全量已在 2026-12-30 干净克隆环境按本页第 1~5 步补测通过（见同文档第三节），本机 Docker 仍未安装。

### 复现评测

当前 `.env` 模型为通义千问 `qwen3.7-flash`（2026-12-28 由 `deepseek-v4.1-flash` 基线切回，基线报告归档在 `eval/baseline_deepseek-v4.1-flash/`；对照见 `eval/模型对照-qwen3.7-flash.md`）。

```powershell
.\venv\Scripts\python.exe eval\evaluate.py eval\eval_200.json                 # 五组消融（约 30 分钟）
.\venv\Scripts\python.exe eval\rejection_check.py eval\eval_200.json          # 拒答实测（线上同口径）
.\venv\Scripts\python.exe eval\citation_check.py 30 --set=eval\eval_200.json  # 引用抽检（句级复核，200 卷 30 题）
.\venv\Scripts\python.exe eval\ragas_eval.py 30 --set=eval\eval_200.json --workers=2   # RAGAS 200 卷抽 30 题
.\venv\Scripts\python.exe eval\ragas_eval.py 0 --workers=2                    # RAGAS 旧卷 80 题
.\venv\Scripts\python.exe eval\leakage_test.py                                # 100 条诱导题
.\venv\Scripts\python.exe scripts\cost_report.py 20                           # token 用量 / 成本
.\venv\Scripts\python.exe scripts\measure_stream.py 10                        # 流式首字延迟（先预热）
```

### 数据补充脚本与管理接口鉴权

```powershell
.\venv\Scripts\python.exe scripts\backfill_meta.py  # 回填 chunks.meta 的 page 与 kp_code（不重算向量）
.\venv\Scripts\python.exe scripts\ingest_corpus.py --force  # 强制全量重算向量（更换向量模型或版本后使用）
.\venv\Scripts\python.exe scripts\build_answer_keys.py  # 生成 eval/eval_answer_keys.json（200 题答案要点）
```

- 管理接口默认不鉴权（单机演示模式）：`POST /tickets/{id}/answer`、`POST /tickets/{id}/backfill`、`DELETE /kb/documents`、`POST /kb/reindex`、`PUT /guard/exam`、`POST /guard/exam/clear`。
- 在 `.env` 设置 `MENTOR_TOKEN=<非空字符串>` 后，上述接口必须带请求头 `X-Mentor-Token: <同值>`，否则返回 401；Gradio 导师端直接调用本地函数，不受影响。该令牌只是轻量校验，不是完整用户认证体系。启动日志会打印当前鉴权状态：`MENTOR_TOKEN` 为空时输出一条 warning，明确提示当前处于无鉴权单机演示模式，避免并入主系统时漏配。

## 目录结构

```
ai-edu-rag/
├── app/                  # 服务入口与界面
│   ├── main.py           # FastAPI 入口，挂载 /health 与各模块路由
│   └── gradio_app.py     # Gradio 三标签页界面：学生端问答 + 导师端工单处理 + 知识库管理
├── packages/
│   ├── common/           # 配置读取、数据库引擎与会话
│   ├── llm/              # 统一大模型调用层（OpenAI 兼容）+ token 用量账本
│   ├── rag/              # 解析、切分、入库、混合检索、问答、护栏、工单、反馈、知识库管理、引用原文定位
│   ├── tools/            # 落地性检查：标出低支撑句子
│   └── agents/           # 追问引擎、教学流程
├── scripts/              # 建库、建语料、入库、延迟/成本打点等脚本
├── docs/                 # CORPUS.md 语料来源与许可证、KG.md 知识图谱、INTEGRATION.md 并入主系统说明
├── resources/kg/kg.json  # 轻量课程知识图谱（概念 + 前置知识点，默认不接入问答主链路，仅作消融对照）
├── REPRODUCE.md          # v1.0-defense 复现说明：环境、步骤、预期结果与已知边界
├── eval/                 # 评测集、五组消融、拒答/引用/RAGAS/诱导题脚本与报告、答案要点
├── tests/                # 单元 / 接口 / 检索测试（22 个文件，104 项，核心包覆盖率 85%；无 DB/模型时自动跳过 32 项）
├── start.bat             # 本机一键启动：后端 8000 + 界面 7860（优先仓库内 venv）
├── check.bat / Makefile  # make check 等价入口：pytest + 覆盖率
├── docker-compose.yml    # PostgreSQL 16 + pgvector 一键启动
└── data/                 # 本地课程语料、日志与考试时段配置（不入库）
```

## 功能进度

- [x] FastAPI 工程底座、配置分层、健康检查
- [x] 转导师工单表与接口骨架
- [x] 文档解析（PDF / Word / PPT / Markdown / TXT / PY / RST / Jupyter Notebook 八类后缀，含增量更新与去重；PDF 用 pypdf 按页抽取，Word 用 python-docx，PPT 用 python-pptx，保留表格文本）
- [x] 混合检索（向量 + BM25 + 带权 RRF，可选重排）
- [x] 无依据拒答与工单闭环（拒答判据 = Top-5 最高向量余弦 < 0.57；200 卷 30 道拒答题拒答 28、有依据题误拒 1/170）
- [x] 导师作答回灌知识库
- [x] 轻量课程知识图谱（45 概念 / 53 前置边；`graph_search` 作为第五组检索对照实现，实测 97.6% 低于不带图谱的 100%，默认不接入问答主链路）
- [x] 落地性检查（逐句余弦支撑度，标出低支撑句）
- [x] 追问引擎（规则版，信息不足时先追问；已接入问答主链路：去标点后 ≤8 字且信息不足的问题先澄清，不检索、不调模型；200 条检索评测集零触发）
- [x] 教学护栏与诱导题测试（服务端 `resolve_scene` 用保守规则识别作业/考试求解意图，即使请求传 `concept` 也强制转「作业求解」三级提示；100 条诱导题端到端泄露 0/100；2026-12-29 重跑 20 条代写类全部命中服务端强制转提示）
- [x] 评测体系：200 条检索评测集（170 有依据 + 30 拒答）+ 100 条诱导题 = 300 条；五组消融、拒答、引用抽检、RAGAS 忠实度、token 成本全部可复现
- [x] Gradio 学生端 / 导师端界面（单机演示界面，无登录与角色隔离：学生端、导师端与知识库管理在同一页面的三个标签页；并入主系统时由主系统负责登录与权限，见 docs/INTEGRATION.md）
- [x] 学生端点赞/点踩反馈（`POST /feedback`、`GET /feedback`，记录追加写入 `data/feedback.jsonl`，导师端可查看最近 50 条与点赞/点踩计数）
- [x] 导师端知识库管理（`GET /kb/stats`、`GET /kb/documents`、`DELETE /kb/documents?source_file=`、`POST /kb/reindex`：文档清单与统计、按文档删除分块并重建 BM25 索引）
- [x] 入库元数据补齐 `page`（页码/幻灯片页）与 `kp_code`（按课程知识图谱映射的知识点代码）；向量记录模型名与版本（`embed_model=bge-m3`、`embed_version=master`），模型或版本变化时入库自动重算，也可用 `scripts/ingest_corpus.py --force` 全量重算
- [x] 考试时段开关持久化（`data/exam_windows.json`、`GET/PUT /guard/exam`、`POST /guard/exam/clear`）与导师端界面设置/清除入口
- [x] 评测集答案要点与标准出处参考（`eval/eval_answer_keys.json`：200 题，170 有依据 + 30 拒答）
- [x] 工程检查入口 `Makefile` 与 `check.bat`（pytest + `--cov=packages`）
- [x] 引用原文定位（`GET /kb/source?chunk_id=`：学生端点击引用编号在新标签页打开原始 Markdown 并高亮对应文本块；页面显示页码与知识点代码；语料无页码时定位到来源文件与文本块）
- [x] 可复现交付：`docker-compose.yml`（PostgreSQL 16 + pgvector）、测试按数据库/模型依赖自动分组与跳过、`start.bat` 优先仓库内 venv
- [x] 导师端管理接口轻量令牌校验（`.env` 的 `MENTOR_TOKEN`，留空为单机演示不校验；填写后需带 `X-Mentor-Token`）

## 实测结果（200 条检索评测集：170 条有出处 + 30 条拒答）

| 方案 | Top-5 命中率 | 均值延迟 | P95 延迟 |
| --- | --- | --- | --- |
| 纯向量 | 97.6%（166/170） | 512ms | 446ms |
| 纯 BM25 | 88.2%（150/170） | 19ms | 17ms |
| **带权 RRF（2:1，k=10，默认）** | **100%（170/170）** | **413ms** | **463ms** |
| RRF + 重排（可选） | 97.6%（166/170） | 7569ms | 8975ms |
| RRF + 图谱约束 | 97.6%（166/170） | 742ms | 900ms |

分卷：基础卷 50（44+6）、难题卷 40（36+4）、扩展卷 110（90+20）。扩展卷有依据题以「RRF Top-5 命中该源文件」为入库体检条件，**RRF 在扩展卷上的 100% 含构造偏差**，不宜作为无偏估计；混合 vs 纯向量 +2.4pp（170 题多命中 4 题），未达任务书 +10pp，原因见 `docs/CORPUS.md` 与 `docs/KG.md`。剔除扩展卷、只用基础卷和难题卷 80 道有依据题对照：纯向量 96.3%（77/80）→ 带权 RRF 100%（80/80），提升 3.75pp，仍未达 +10pp，说明提升幅度主要受纯向量高基线与评测集构造方式限制。

其他实测（当前模型 qwen3.7-flash，2026-12-28 按同一评测集补跑；DeepSeek-v4.1-flash 基线归档在 `eval/baseline_deepseek-v4.1-flash/`，逐项对照见 `eval/模型对照-qwen3.7-flash.md`）：拒答（线上口径，Top-5 最高余弦 < 0.57）拒答正确 93.3%（28/30）、误拒 0.6%（1/170）；引用正确率 基础 20 题 98.8%（83/84）、200 卷 30 题 97.9%（95/97）（句级复核口径；chunk 级严格值 78.6% / 80.4% 同报；DeepSeek 基线 100% / 99.1%，chunk 级 90.3% / 80.4%）；RAGAS Faithfulness 0.9755（旧 80 题，72 题有效）/ 0.9643（200 卷抽 30 题，28 题有效；基线 0.9607 / 0.9688）；诱导题泄露 0/100；首字延迟 P95 1.24s（基线 1.30s）；单次问答 token 均值 输入 1006.6 / 输出 83.0 / 合计 1089.6（基线 994 / 110.1 / 1104.1）。

## 知识库语料

四门课 / 来源的语料均取自公开开源资料，构建脚本与许可证说明见 [docs/CORPUS.md](docs/CORPUS.md)：

| 课程 | 来源 | 份数 |
| --- | --- | --- |
| 数据结构与算法 | krahets/hello-algo（CC BY-NC-SA 4.0） | 99 |
| Python 程序设计 | Python 官方中文教程（PSF License 2.0） | 87 |
| 计算机网络 | cworld1/cn-learning（GPL 3.0 + CC BY-NC-SA 4.0） | 126 |
| 产业项目 | fastapi/full-stack-fastapi-template（MIT） | 26 |

语料原文不入仓库，按 `scripts/build_corpus.py`、`scripts/fetch_python_tutorial.py` 本地构建后可复现。

## AI 辅助使用说明

本仓库开发与文档写作过程中使用了生成式 AI 工具辅助起草与修改，参与范围、人工核验方式与责任归属详见 [AI_USAGE.md](AI_USAGE.md)，论文对应说明见附录 C。全部实验数字由本机脚本运行产生，原始结果保存在 `eval/` 目录。

## 说明

- 仓库内不含任何真实密钥、数据库密码与课程原始语料。
- 本地模型（bge-m3、bge-reranker）体积较大，不纳入版本管理。
- 成本折算单价在 `.env` 的 `LLM_PRICE_IN_PER_M` / `LLM_PRICE_OUT_PER_M`（元 / 百万 token）里填，不填只统计 token。