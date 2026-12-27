# AI_EDU 教学智能体 · RAG 知识库问答模块

面向《Python 程序设计》《数据结构与算法》《计算机网络》等课程的 RAG 问答模块：学生提问 → 检索课程知识库 → 有依据作答，无依据拒答并转导师工单，导师作答后可一键回灌知识库。

本项目为本科毕业设计，模块化组织在 `packages/` 下，便于后续并入 AI_EDU 主仓。

## 快速开始（先看这里）

要求：Windows、Python 3.11、PostgreSQL 16 + pgvector。作者本机的虚拟环境在 `ai-edu-rag` 上一级目录（`..\venv`），`start.bat` 已按这个路径写好。

### 方式一：双击启动（本机推荐）

先确认 PostgreSQL 服务是运行状态（PowerShell：`Get-Service postgresql-x64-16` 为 `Running`），然后双击仓库根目录的 `start.bat`。脚本会：

1. 打开“后端 8000”窗口，启动 `uvicorn app.main:app`；
2. 打开“界面 7860”窗口，启动 `python -m app.gradio_app`；
3. 自动打开浏览器访问 `http://127.0.0.1:7860`。

两个命令行窗口要保持打开。接口文档在 `http://127.0.0.1:8000/docs`，健康检查在 `http://127.0.0.1:8000/health`。如果 PostgreSQL 没启动，用管理员 PowerShell 执行：

```powershell
Start-Service postgresql-x64-16
```

### 方式二：手动启动（两个 PowerShell 窗口）

**窗口 A（后端）**

```powershell
cd "D:\23524\毕业设计\豆包学习计划\ai-edu-rag"
& "D:\23524\毕业设计\豆包学习计划\venv\Scripts\python.exe" -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

**窗口 B（界面）**

```powershell
cd "D:\23524\毕业设计\豆包学习计划\ai-edu-rag"
& "D:\23524\毕业设计\豆包学习计划\venv\Scripts\python.exe" -m app.gradio_app
```

等窗口出现 `Application startup complete` 和 `Running on local URL` 后再打开 `http://127.0.0.1:7860`。第一次提问可能有 20 到 40 秒冷启动，演示前先问一句“栈和队列的区别是什么？”预热。

### 首次配置（新克隆仓库时）

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env      # 填入自己的 API Key 与数据库密码
.\venv\Scripts\python.exe scripts\init_db.py
```

### 复现评测

```powershell
.\venv\Scripts\python.exe eval\evaluate.py eval\eval_200.json                 # 五组消融（约 30 分钟）
.\venv\Scripts\python.exe eval\rejection_check.py eval\eval_200.json          # 拒答实测（线上同口径）
.\venv\Scripts\python.exe eval\citation_check.py 30 --set=eval\eval_200.json  # 引用抽检（句级复核）
.\venv\Scripts\python.exe eval\ragas_eval.py 30 --set=eval\eval_200.json      # RAGAS 忠实度抽样
.\venv\Scripts\python.exe eval\leakage_test.py                                # 100 条诱导题
.\venv\Scripts\python.exe scripts\cost_report.py 20                           # token 用量 / 成本
```

### 测试与数据补充脚本

```powershell
.\check.bat                                         # 等价于 make check：pytest + 核心包覆盖率（102 项，85%）
.\venv\Scripts\python.exe scripts\backfill_meta.py  # 回填 chunks.meta 的 page 与 kp_code（不重算向量）
.\venv\Scripts\python.exe scripts\build_answer_keys.py  # 生成 eval/eval_answer_keys.json（200 题答案要点）
```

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
├── resources/kg/kg.json  # 轻量课程知识图谱（概念 + 前置知识点）
├── eval/                 # 评测集、五组消融、拒答/引用/RAGAS/诱导题脚本与报告、答案要点
├── tests/                # 单元 / 接口 / 检索测试（22 个文件，102 项，核心包覆盖率 85%）
├── start.bat             # 本机一键启动：后端 8000 + 界面 7860
├── check.bat / Makefile  # make check 等价入口：pytest + 覆盖率
└── data/                 # 本地课程语料、日志与考试时段配置（不入库）
```

## 功能进度

- [x] FastAPI 工程底座、配置分层、健康检查
- [x] 转导师工单表与接口骨架
- [x] 文档入库（PDF / Word / PPT / Markdown / TXT / PY / RST / Jupyter Notebook 八类后缀，含增量更新与去重）
- [x] 混合检索（向量 + BM25 + 带权 RRF，可选重排）
- [x] 无依据拒答与工单闭环（拒答判据 = Top-5 最高向量余弦 < 0.57；200 卷 30 道拒答题拒答 28、有依据题误拒 1/170）
- [x] 导师作答回灌知识库
- [x] 轻量课程知识图谱（45 概念 / 53 前置边，检索时作概念约束召回）
- [x] 落地性检查（逐句余弦支撑度，标出低支撑句）
- [x] 追问引擎（规则版，问题信息不足时先追问）
- [x] 教学护栏与诱导题测试（100 条诱导题端到端泄露 0/100）
- [x] 评测体系：200 条检索评测集（170 有依据 + 30 拒答）+ 100 条诱导题 = 300 条；五组消融、拒答、引用抽检、RAGAS 忠实度、token 成本全部可复现
- [x] Gradio 学生端 / 导师端界面
- [x] 学生端点赞/点踩反馈（`POST /feedback`、`GET /feedback`，记录追加写入 `data/feedback.jsonl`，导师端可查看最近 50 条与点赞/点踩计数）
- [x] 导师端知识库管理（`GET /kb/stats`、`GET /kb/documents`、`DELETE /kb/documents?source_file=`、`POST /kb/reindex`：文档清单与统计、按文档删除分块并重建 BM25 索引）
- [x] 文档解析覆盖 PDF / Word / PPT / Markdown / TXT / PY / RST / Jupyter 笔记本（PDF 用 pypdf 按页抽取，Word 用 python-docx，PPT 用 python-pptx；保留表格文本）
- [x] 入库元数据补齐 `page`（页码/幻灯片页）与 `kp_code`（按课程知识图谱映射的知识点代码）；向量记录模型名与版本（`embed_model=bge-m3`、`embed_version=master`）
- [x] 考试时段开关持久化（`data/exam_windows.json`、`GET/PUT /guard/exam`、`POST /guard/exam/clear`）与导师端界面设置/清除入口
- [x] 追问引擎接入问答主链路：去标点后 ≤8 字且信息不足的问题先追问澄清，不检索、不调模型（200 条检索评测集零触发，不改变既有指标）
- [x] 评测集答案要点与标准出处参考（`eval/eval_answer_keys.json`：200 题，170 有依据 + 30 拒答）
- [x] 工程检查入口 `Makefile` 与 `check.bat`（pytest + `--cov=packages`）
- [x] 引用原文定位（`GET /kb/source?chunk_id=`：学生端点击引用编号在新标签页打开原始 Markdown 并高亮对应文本块；页面显示页码与知识点代码；语料无页码时定位到来源文件与文本块）

## 实测结果（200 条检索评测集：170 条有出处 + 30 条拒答）

| 方案 | Top-5 命中率 | 均值延迟 | P95 延迟 |
| --- | --- | --- | --- |
| 纯向量 | 97.6%（166/170） | 512ms | 446ms |
| 纯 BM25 | 88.2%（150/170） | 19ms | 17ms |
| **带权 RRF（2:1，k=10，默认）** | **100%（170/170）** | **413ms** | **463ms** |
| RRF + 重排（可选） | 97.6%（166/170） | 7569ms | 8975ms |
| RRF + 图谱约束 | 97.6%（166/170） | 742ms | 900ms |

分卷：基础卷 50（44+6）、难题卷 40（36+4）、扩展卷 110（90+20）。扩展卷有依据题以「RRF Top-5 命中该源文件」为入库体检条件，**RRF 在扩展卷上的 100% 含构造偏差**，不宜作为无偏估计；混合 vs 纯向量 +2.4pp（170 题多命中 4 题），未达任务书 +10pp，原因见 `docs/CORPUS.md`、`docs/KG.md` 和 `05-评测实验与交付/评测与现场测试记录.md`。

其他实测：拒答（线上口径，Top-5 最高余弦 < 0.57）拒答正确 93.3%（28/30）、误拒 0.6%（1/170）；引用正确率 基础 20 题 100%（72/72）、200 卷 30 题 99.1%（106/107）（句级复核口径；chunk 级严格值 90.3% / 80.4% 同报）；RAGAS Faithfulness 0.9607（80 题）/ 0.9688（200 卷抽 30 题）；诱导题泄露 0/100；首字延迟 P95 1.30s；单次问答 token 均值 输入 994 / 输出 110.1 / 合计 1104.1。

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

本仓库的应用代码、测试与评测脚本、图表脚本及文档在开发过程中使用了生成式 AI 工具（豆包 AI 助手）辅助起草与修改；代码中的模块与函数注释（docstring）同样由 AI 辅助生成后经人工确认。系统运行时经统一 LLM 抽象层调用 `deepseek-v4.1-flash` 生成答案并作为 RAGAS 评测裁判，属于被评测系统的组成部分。AI 参与范围、人工核验方式与责任归属详见 [AI_USAGE.md](AI_USAGE.md)，论文对应说明见附录 C。全部实验数字由本机脚本运行产生，原始结果保存在 `eval/` 目录。

## 说明

- 仓库内不含任何真实密钥、数据库密码与课程原始语料。
- 本地模型（bge-m3、bge-reranker）体积较大，不纳入版本管理。
- 成本折算单价在 `.env` 的 `LLM_PRICE_IN_PER_M` / `LLM_PRICE_OUT_PER_M`（元 / 百万 token）里填，不填只统计 token。