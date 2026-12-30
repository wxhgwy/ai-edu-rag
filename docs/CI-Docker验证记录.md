# Docker / CI 验证记录

> 对应郑老师 2026-12-29 回信建议：借有 Docker 的机器或在仓库加最小 GitHub Actions 工作流，实跑 `docker compose up -d db` + `init_db.py` + 离线单元测试，并归档绿色运行记录。

## 一、绿色运行记录

| 项目 | 内容 |
| --- | --- |
| 工作流 | `.github/workflows/docker-db-offline-tests.yml`（名称 `docker-db-offline-tests`） |
| 触发方式 | push 到 `main`（也支持 `pull_request` 与 `workflow_dispatch`） |
| 提交 | `92cbbaf`（fix: 按 12-29 回信补 RAGAS 跳过题核查、引用风格分析与无鉴权启动提示，加 Docker CI） |
| 运行编号 | run **52413967108**（run_number 1） |
| 运行环境 | GitHub Actions `ubuntu-latest`，Python 3.11 |
| 开始 / 完成（UTC） | 2026-12-29 00:06:11 / 00:07:06（北京时间 08:06 / 08:07） |
| 结论 | **success（全步骤绿色）** |
| 运行地址 | https://github.com/wxhgwy/ai-edu-rag/actions/runs/52413967108 |

步骤结果（均 `completed / success`）：

| 步骤 | 验证内容 |
| --- | --- |
| Checkout | 拉取仓库代码 |
| Start PostgreSQL 16 + pgvector with docker compose | 在 runner 上实际执行 `docker compose up -d db`，等待容器 `ai-edu-rag-db` 健康检查 `healthy`，打印 `docker compose ps` 与容器日志 |
| Set up Python 3.11 | 安装 Python 3.11 |
| Install minimal dependencies for offline tests | 按 `requirements-ci.txt` 安装最小依赖集（固定版本，与 `requirements.txt` 一致） |
| Prepare .env from .env.example | `cp .env.example .env`（默认 `DB_HOST=127.0.0.1`、`DB_PORT=5432`、`edu_rag/postgres/postgres`） |
| Initialize database schema and vector extension | 执行 `python scripts/init_db.py`，连接 compose 启动的数据库，`CREATE EXTENSION IF NOT EXISTS vector` 并建表 |
| Verify tables and pgvector extension inside container | 在容器内执行 `psql -U postgres -d edu_rag -c "\dt"` 与查询 `pg_extension` 中的 `vector` 扩展 |
| Run offline unit tests (no db / model markers) | `python -m pytest -m "not db and not model" -q`，72 项离线单元/接口测试全部通过（退出码 0） |

结论：`docker-compose.yml`（`pgvector/pgvector:pg16` 镜像、库名/账号/密码、5432 端口、`ai_edu_pgdata` 卷、`pg_isready` 健康检查）与 `scripts/init_db.py` 在干净 Ubuntu + Docker 环境中真实可运行，拿到了可复核的绿色运行记录。

## 二、CI 未覆盖的范围（如实说明）

1. **未下载 bge-m3（约 2 GB）也未构建、入库 338 份语料**：CI 数据库为空库；`tests/conftest.py` 检测到 `chunks` 不足 1700 行与缺少模型时，会把带 `db` / `model` 标记的 32 项测试跳过或按 marker 排除，因此 CI 实际执行的是 72 项离线用例。
2. **完整 104 项测试与 85% 覆盖率**：工作区本机实测 `104 passed，1287 条语句 / 192 条未覆盖，覆盖率 85%`（2026-12-29 复跑）；2026-12-30 又在干净克隆隔离环境复测一次，结果一致（见第三节）。
3. **生成侧评测未在 CI 运行**：需要 API Key 与网络调用；相关结果与复现命令见 `REPRODUCE.md` 第三节。
4. **本机仍未安装 Docker**：本机走 README 第 1 步方式 B（本机 PostgreSQL 16 + pgvector）；Docker 路径由本 CI 记录验证。

## 三、补做：干净克隆完整复现（2026-12-30）

> 对应郑老师 2026-12-29 晚回信："第二台机器按 README 做'下载 bge-m3、入库、104 项测试'仍未做。有条件就在 1 月 5 日前补一次；补不了，就在答辩材料里把 CI 的 72 项和本机全量 104 项分开写。"

2026-12-30 17:44—18:27 在同一台电脑上用**完全隔离的干净环境**（非第二台物理机）完成全流程：

| 步骤 | 操作 | 结果 |
| --- | --- | --- |
| 干净克隆 | `git clone --depth 1 https://github.com/wxhgwy/ai-edu-rag.git` 到独立目录 | 提交 `286ddfe`，无 `.env` / `data/raw` / `venv` |
| 新建环境 | `python -m venv venv` + `pip install -r requirements.txt` | 退出码 0，耗时 16 分 03 秒；`pip freeze` 197 行 |
| 重新下载模型 | `modelscope download BAAI/bge-m3 --local-dir <独立目录>` | 退出码 0，约 1 分 30 秒，4.3 GB |
| 重新构建语料 | 重新 clone 3 个公开源仓库 + `build_corpus.py` + `fetch_python_tutorial.py` | **338 份文档**（99 + 126 + 26 + 87） |
| 独立建库 | 新建数据库 `edu_rag_repro`（原 `edu_rag` 未动）+ `scripts/init_db.py` | `INIT_DB_OK`，vector 扩展与表创建成功 |
| 全量入库 | `BGE_M3_PATH=<独立模型目录> scripts/ingest_corpus.py` | 退出码 0，失败 0，耗时 24 分 14 秒；**338 份 / 1783 个文本块**（较工作区 1779 多 4 块：Python 424→426、数据结构 614→616，系上游仓库更新） |
| 全量测试 | `BGE_M3_PATH=<独立模型目录> pytest -q --cov=packages` | **104 passed in 56.45s**；覆盖率 **85%（1287 条语句 / 192 条未覆盖）**，与工作区一致 |
| 冒烟 | `hybrid_search("TCP 为什么需要三次握手？")`；`GET /health` | 返回 5 条结果（Top-1 0.9789）；`/health` 200 `{"status":"ok"}`；`MENTOR_TOKEN` 为空时按预期输出无鉴权 warning |

**边界**：① 同一台物理机上的隔离环境，不是另一台物理机；② 本机 Docker 仍未安装，本节走 README 方式 B（本机 PostgreSQL + 独立库），CI 的 72 项离线测试与本节 104 项继续分开表述；③ 未重跑需要外部大模型 Key 的生成侧评测；④ 复现完成后独立库与临时目录已清理，原始日志归档在工作区 `05-评测实验与交付/复现验证-2026-12-30/`。
