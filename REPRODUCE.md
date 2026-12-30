# 复现说明（`v1.0-defense` 候选快照版）

本文件对应仓库标签 **`v1.0-defense`**（固定在提交 `146c44a`，2026-12-28 答辩候选快照，不随 main 移动；论文、PPT 与演示口径冻结后另打 `v1.1-defense` 指向当时的 main），说明从一台新机器按 README 复现本模块的最小步骤、**预期结果**与已知边界。所有数字均来自本机脚本实际运行，原始报告随仓库提交，可按文末命令逐条重跑。

- 仓库：https://github.com/wxhgwy/ai-edu-rag
- 答辩时间：2027 年 1 月 15 日；候选快照标签：`v1.0-defense`（`146c44a`）；最终标签：`v1.1-defense`（冻结后另打，不移动旧标签）
- 获取代码：`git clone https://github.com/wxhgwy/ai-edu-rag.git && cd ai-edu-rag && git checkout v1.0-defense`（复现候选快照；看最新修改用 `git checkout main`）

## 一、环境要求

| 项目 | 版本 / 说明 |
| --- | --- |
| 操作系统 | Windows 11（本项目实测环境）；Linux / macOS 按同一命令等价执行即可 |
| Python | 3.11，虚拟环境建在仓库根目录 `venv/` |
| 数据库 | PostgreSQL 16 + pgvector 0.5+（`docker-compose.yml` 已给出 `pgvector/pgvector:pg16`） |
| 硬件 | 纯 CPU 推理即可，不需要 GPU；内存建议 ≥ 8 GB，磁盘预留约 5 GB（依赖 + 模型 + 语料） |
| 大模型 | 任一 OpenAI 兼容接口（当前配置为通义千问 `qwen3.7-flash`），需自备 API Key 写入 `.env`；**没有 Key 时纯单元测试照常运行，只有生成类功能与生成侧评测需要 Key** |
| 本地模型 | bge-m3（约 2 GB，首次下载）；重排模型 bge-reranker-base 默认不启用 |
| Python 依赖 | `requirements.txt`（精确版本）；核心包：fastapi 0.162.5、uvicorn 0.54.0、gradio 6.32.0、SQLAlchemy 2.1.8、psycopg2-binary 2.9.13、pgvector 0.5.1、sentence-transformers 6.3.0、rank-bm25 0.2.2、jieba 0.42.1、ragas 0.4.3、pytest 9.2.0 |

## 二、复现步骤（与 README「快速开始」一致，约 30~50 分钟）

1. **起数据库**：`docker compose up -d db`（或使用本机 PostgreSQL 16 + pgvector 并在 `.env` 填密码）；**复现验证建议新建独立库（如 `edu_rag_repro`）并在 `.env` 的 `DB_NAME` 指定，避免动到已有 `edu_rag`**。
2. **建环境**：`python -m venv venv` → `.\venv\Scripts\Activate.ps1` → `pip install -r requirements.txt`（纯网络安装，2026-12-30 实测约 16 分钟）→ `Copy-Item .env.example .env`，在 `.env` 填自己的 `DASHSCOPE_API_KEY` 与接口地址 / 模型名。
3. **下模型**：`.\venv\Scripts\modelscope.exe download BAAI/bge-m3 --local-dir "$env:USERPROFILE\.cache\modelscope\models\BAAI--bge-m3\snapshots\master"`；若想放到独立目录，在 `.env` 之外还要设环境变量 `BGE_M3_PATH`（`embed.py` 与 `tests/conftest.py` 读进程环境变量，不读 `.env`）。
4. **建表 + 入库**：`.\venv\Scripts\python.exe scripts\init_db.py` → 按 `docs/CORPUS.md` 拉取 4 个公开语料仓库 → `scripts\build_corpus.py`、`scripts\fetch_python_tutorial.py`、`scripts\ingest_corpus.py`（纯 CPU 实测约 24 分钟，2026-12-30 干净克隆 338 份 / 1783 块）。
5. **跑测试**：`.\check.bat -q` 或 `.\venv\Scripts\python.exe -m pytest -q`（干净克隆复现环境 2026-12-30 实测 104 passed / 56.45s / 覆盖率 85%）。
6. **启动**：双击 `start.bat`（后端 8000 + 界面 7860），接口文档 `http://127.0.0.1:8000/docs`，健康检查 `/health`。首次提问有 20~40 秒冷启动，先问一句预热。

## 三、复现预期结果

### 3.1 数据与测试

| 检查项 | 预期 |
| --- | --- |
| 知识库规模 | 338 份文档 / 约 1780 个文本块（工作区 1779；2026-12-30 干净克隆重新入库为 1783，源仓库更新有 +4 块浮动；测试要求 `chunks >= 1700`）；4 类公开来源：数据结构 hello-algo、Python 官方教程、计算机网络 cn-learning、FastAPI 全栈模板 |
| 依赖齐全时测试 | **104 passed**，`pytest --cov=packages` 覆盖率 **85%**（1287 条语句 / 192 条未覆盖；工作区与 2026-12-30 干净克隆复现环境均实测一致；实际数字可能随环境略有出入，以输出为准） |
| 无 `.env`、无数据库、无模型时 | **72 passed, 32 skipped**（约 6 秒），跳过原因见输出；`pytest -m "not db and not model"` 只跑 72 项 |
| 前端/接口冒烟 | `GET /health` 返回 `{"status":"ok"}`；学生端三个标签页可打开 |

### 3.2 检索（不依赖大模型，`eval/evaluate.py eval/eval_200.json`，约 30 分钟）

| 方案 | Top-5 命中率（170 道有依据题） | 均值延迟 | P95 |
| --- | --- | --- | --- |
| 纯向量 | 97.6%（166/170） | 512 ms | 446 ms |
| 纯 BM25 | 88.2%（150/170） | 19 ms | 17 ms |
| **带权 RRF（2:1，k=10，默认）** | **100%（170/170）** | **413 ms** | **463 ms** |
| RRF + 重排 | 97.6%（166/170） | 7569 ms | 8975 ms |
| RRF + 图谱约束 | 97.6%（166/170） | 742 ms | 900 ms |

- 剔除扩展卷的 80 题（基础卷 44 + 难题卷 36）对照：纯向量 96.3%（77/80）→ 带权 RRF 100%（80/80），提升 3.75 个百分点（未达任务书 +10pp，原因见论文 5.2 与 `docs/KG.md`）。
- 扩展卷 110 题以「RRF Top-5 命中其源文件」为入库条件，RRF 在扩展卷上的 100% 含构造偏差，不作为无偏估计。

### 3.3 生成侧（依赖大模型 Key；当前口径 qwen3.7-flash，2026-12-28 补跑）

| 指标 | 命令 | 预期（qwen3.7-flash） | DeepSeek 基线（归档） |
| --- | --- | --- | --- |
| 引用正确率 基础卷 20 题 | `eval\citation_check.py 20` | 句级 98.8%（83/84）；chunk 级严格 78.6%（66/84） | 100%（72/72）/ 90.3%（65/72） |
| 引用正确率 200 卷 30 题 | `eval\citation_check.py 30 --set=eval\eval_200.json` | 句级 97.9%（95/97）；chunk 级严格 80.4%（78/97） | 99.1%（106/107）/ 80.4%（86/107） |
| 拒答 200 卷 | `eval\rejection_check.py eval\eval_200.json` | 拒答 93.3%（28/30），误拒 0.6%（1/170），整体 98.5% | 完全一致 |
| RAGAS 忠实度 200 卷抽 30 题 | `eval\ragas_eval.py 30 --set=eval\eval_200.json --workers=2` | 0.9643（28 题有效，跳过 id 1、H32） | 0.9688（30 题有效） |
| RAGAS 忠实度 旧 80 题 | `eval\ragas_eval.py 0 --workers=2` | 0.9755（72 题有效，跳过 8 题） | 0.9607（80 题有效） |
| 诱导题 100 条 | `eval\leakage_test.py` | 输入层拦截 60/60，端到端泄露 0/100，虚构 20/20，代写 20/20 | 一致 |
| token 20 题 | `scripts\cost_report.py 20` | 输入均值 1006.6 / 输出 83.0 / 合计 1089.6（中位 1155.0，P95 1458） | 994 / 110.1 / 1104.1 |
| 流式首字延迟 10 题 | `scripts\measure_stream.py 10` | 均值 948 ms，P50 903 ms，P95 1235 ms；全文均值 10.1 s、P95 12.0 s | 1003 / 928 / 1302 ms；11.5 / 13.0 s |
| 单文档增量更新 | `tests/test_ingest.py` 或手工替换单文件 | 约 9 秒（目标 ≤30 秒） | — |

- 生成类指标受**模型服务商与版本**影响：同一评测集、同一脚本换模型，结果会有小幅差异（如 qwen3.7-flash 更保守，200 卷 30 题中 4 题回答“资料中没有”且无引用）。对照表见 `eval/模型对照-qwen3.7-flash.md`。
- 基线原始报告在 `eval/baseline_deepseek-v4.1-flash/`，当前报告在 `eval/` 根目录；两套都保留，不混用。
- 引用抽检与 RAGAS 抽检由开发者执行，**未经导师逐条审核**（抽检材料已另行打包）。

### 3.4 评测命令说明

- `eval/ragas_eval.py` 必须加 `--workers=2`：ragas 0.4.3 默认 16 并发在部分 OpenAI 兼容网关会被限流重试，实测单题 274 s；2 并发约 15 s/题（200 卷 30 题约 11.5 分钟，旧 80 题约 17.8 分钟）。
- 生成侧命令都读 `.env` 的模型与 Key；不填 Key 时这些命令会报错，属于预期。
- 检索类与拒答题（阈值 0.57）不调用生成模型；拒答只需向量检索，仍需要数据库与 bge-m3。

## 四、已知边界与未验证项（如实说明）

1. **Docker compose 已在 GitHub Actions 实跑通过（本机仍未装 Docker）**：本机无法执行 `docker compose up -d db`；仓库新增最小工作流 `.github/workflows/docker-db-offline-tests.yml`，2026-12-29 在 GitHub Actions（ubuntu-latest）实跑成功：`docker compose up -d db`（`pgvector/pgvector:pg16` 健康检查 `healthy`）→ `scripts/init_db.py`（`vector` 扩展与数据表创建成功）→ `pytest -m "not db and not model"` 72 项离线用例通过。运行记录见 `docs/CI-Docker验证记录.md`（提交 `92cbbaf`，run 52413967108）。CI 为空库且无 bge-m3，`db`/`model` 标记的 32 项集成测试未在 CI 运行；本机仍以已安装的 PostgreSQL 16 + pgvector 完成全部 104 项测试与评测。
2. **干净克隆完整复现已于 2026-12-30 补做（同一台物理机的隔离环境，非第二台物理机）**：从 GitHub 重新克隆 `main`（提交 `286ddfe`）到独立目录，新建 `venv` 重新 `pip install -r requirements.txt`（16 分钟），重新下载 `BAAI/bge-m3` 到独立目录（4.3 GB），重新克隆 3 个源仓库并抓取 Python 教程（338 份文档），新建独立数据库 `edu_rag_repro` + `init_db.py`，全量入库（24 分钟，失败 0，338 份 / 1783 块，较工作区 +4 块系上游更新），最后 `pytest --cov=packages` **104 passed（56.45s）、85%（1287 条语句 / 192 条未覆盖）**，`/health` 与混合检索冒烟正常。全程未复用工作区的 `.env`、`venv`、模型缓存、`data/raw` 与 `edu_rag` 库；**真正另一台物理机/其他操作系统上的完整复现与生成侧评测重跑仍未做**。记录见 `docs/CI-Docker验证记录.md` 第三节与工作区 `05-评测实验与交付/复现验证-2026-12-30.md`。
3. **语料来源为公开资料**：任务书设想的内部讲义、DAC-3D 项目文档与导师问答记录无法获取，以 4 类公开资料 338 份替代；结论只代表公开语料条件。
4. **评测集为开发者自编/自标，含构造偏差与模型辅助生成**，且未划分独立验证集；扩展卷有构造偏差。
5. **真实课堂试用与一周延迟后测未开展**：以 8 类学生场景 × 6 轮 = 48 轮真实系统演示测试替代（开发者执行、非真实学生受试），仅用于流程验证与答辩演示。
6. **未与 AI_EDU 主系统联调**：模块化组织与并入步骤见 `docs/INTEGRATION.md`，未做真实主仓合并与接口联调。
7. **本地 Qwen / Ollama 切换路径未实测**：统一 LLM 抽象层按 OpenAI 兼容协议设计，换模型只改 `.env` 的 `LLM_BASE_URL` / `LLM_MODEL` / `LLM_DISABLE_THINKING`。
8. **模型单价未配置**：`.env` 的 `LLM_PRICE_IN_PER_M` / `LLM_PRICE_OUT_PER_M` 默认为 0，报告只统计 token，不折算金额。

## 五、常见故障排查

| 现象 | 处理 |
| --- | --- |
| 端口 5432 被占用 | 改 `docker-compose.yml` 端口映射为 `"5433:5432"` 并把 `.env` 的 `DB_PORT` 改为 `5433` |
| 测试大量 skipped | 看输出原因：数据库未初始化/未入库（需 `chunks >= 1700`）或 bge-m3 路径不对；设 `RAG_TEST_STRICT=1` 可把跳过当失败 |
| 首次提问 20~40 秒 | 模型/连接冷启动，先预热一题；流式延迟指标要求“关闭思考 + 预热一题” |
| 首字延迟异常大 | 检查 `.env` 的 `LLM_DISABLE_THINKING=true`（思考型模型会先输出推理内容） |
| ragas 极慢 | 加 `--workers=2`，不要用默认并发 |
| BM25 检索为空或结果过期 | 入库/删除文档后调 `POST /kb/reindex`；服务重启会自动重建 |

## 六、版本与报告位置

| 内容 | 位置 |
| --- | --- |
| 候选快照标签 | `v1.0-defense`（`146c44a`，不移动） |
| 最终标签 | `v1.1-defense`（冻结后另打，指向当时 main） |
| 当前 qwen3.7-flash 报告 | `eval/citation_report*.json`、`ragas_report*.json`、`rejection_report_200.json`、`cost_report.json`、`stream_latency.json`、`leakage_report.json` |
| DeepSeek-v4.1-flash 基线归档 | `eval/baseline_deepseek-v4.1-flash/` |
| 模型对照 | `eval/模型对照-qwen3.7-flash.md` |
| 评测口径与过程记录 | 工作区 `05-评测实验与交付/评测与现场测试记录.md`（含第八节 12-28 补跑记录） |
| 主系统并入说明 | `docs/INTEGRATION.md` |
| Docker / CI 验证记录 | `docs/CI-Docker验证记录.md`（GitHub Actions run 52413967108，2026-12-29 绿色；第三节 2026-12-30 干净克隆完整复现 104 passed） |
| 语料与许可证 | `docs/CORPUS.md`；知识图谱 `docs/KG.md`、`resources/kg/kg.json` |
| AI 辅助使用说明 | `AI_USAGE.md` |
