# 知识库语料清单

本模块的知识库由**公开开源资料**构建，覆盖 3 门课程 + 1 个产业项目，满足任务书「入库文档 ≥300 份，覆盖 ≥3 门课程与 ≥1 个产业项目」的指标。

> 受版权与体积限制，语料正文**不进入本仓库**（`.gitignore` 已排除 `data/`）。仓库只保留**构建脚本**，任何人按本文步骤即可在本地复现同一知识库。

## 一、来源与许可证

| 课程 / 项目 | 来源仓库或站点 | 许可证 | 选它的理由 |
| --- | --- | --- | --- |
| 数据结构与算法 | [krahets/hello-algo](https://github.com/krahets/hello-algo) | CC BY-NC-SA 4.0 | 中文开源算法教程，章节完整、每章含知识点与复杂度分析，适合做检索语料 |
| Python 程序设计 | [docs.python.org/zh-cn/3/tutorial](https://docs.python.org/zh-cn/3/tutorial/) | Python 软件基金会许可（PSF License 2.0，中文翻译按 CC0 贡献） | 官方权威教程，术语与示例准确，避免二手笔记的错漏 |
| 计算机网络 | [cworld1/cn-learning](https://github.com/cworld1/cn-learning) | GPL 3.0 + CC BY-NC-SA 4.0 | 按 TCP/IP 分层组织的完整课程笔记，中英对照，覆盖应用层到链路层 |
| 产业项目（Web 后端） | [fastapi/full-stack-fastapi-template](https://github.com/fastapi/full-stack-fastapi-template) | MIT | 官方全栈后端模板，含路由、依赖注入、数据库会话、JWT 鉴权、Alembic 迁移，对应「代码仓库基础文档与注释导入」要求 |

**使用范围说明**：本课题为本科毕业设计，非商业用途，仅本地部署与功能演示，符合 CC BY-NC-SA 的非商业条款。语料不外发、不再分发。

> 任务书中的产业项目名为「DAC-3D」（导师内部项目，无公开资料）。本模块以公开后端项目替代其「产业项目」指标，答辩时按此口径说明，未纳入导师项目内容。

## 二、构建流程

```bash
# 1) 拉取原始资料（浅克隆，只读不修改）
git clone --depth 1 https://github.com/krahets/hello-algo.git data/_sources/hello-algo
git clone --depth 1 https://github.com/cworld1/cn-learning.git data/_sources/cn-learning
git clone --depth 1 https://github.com/fastapi/full-stack-fastapi-template.git data/_sources/fastapi-template

# 2) 清洗并拆分为「一知识点一文档」
python scripts/build_corpus.py          # 生成 data/raw/<课程>/*.md
python scripts/fetch_python_tutorial.py # 抓取官方教程并按小节拆分

# 3) 切分 + 向量化 + 写入 pgvector（增量，可重复执行）
python scripts/ingest_corpus.py
```

## 三、清洗规则

各来源的 Markdown 方言不同，构建脚本做了针对性处理，保证入库的是**可检索的正文**而不是标记噪音：

| 来源 | 处理 |
| --- | --- |
| hello-algo | 去掉图片、`snippet`/`src` 代码占位块、`???` 折叠块、`<u>` 标签与 `$` 公式符号；保留标题层级与正文 |
| Python 官方教程 | HTML 转 Markdown：`pre` → 代码围栏、`dt` 方法签名合并为一行、`p/li/dd/tr` 块级合并、去锚点 `¶`；**修正站点 meta 误声明 ISO-8859-1 导致的乱码**（改用字节流交给解析器检测 UTF-8） |
| cn-learning | 去图片引用与 VuePress `:::` 边界行，按 `###` 小节拆分 |
| fastapi-template | 文档去图片；代码按模块拆分，并为每个模块补一句**中文职责说明**（如「接口依赖注入：当前登录用户、数据库会话、权限校验」），解决纯代码 chunk 无中文语义锚点、中文提问召回不到的问题 |

**踩过的坑（已修）**：`docs__release-notes.md` 是项目变更日志，单文件 686 个 chunk，占产业项目语料的 75%，全是版本号与历史条目，
把正常文档挤出了 Top-5（问「项目本地怎么启动」会召回它）。构建脚本已把变更日志类文档列入排除名单（`PROJECT_DOC_SKIP`），
入库后另跑 `scripts/prune_stale.py` 清掉库里残留的孤儿 chunk。

## 四、入库结果

**当前规模：338 份文档 / 1779 个 chunk**（数据结构与算法 99 份 614 chunk；Python 程序设计 87 份 424 chunk；计算机网络 126 份 518 chunk；产业项目 26 份 223 chunk）。

每条 chunk 的元数据（`meta` JSONB）包含：

| 字段 | 含义 |
| --- | --- |
| `path` | 源文件绝对路径（统一 `resolve()`，避免相对/绝对混用导致重复入库） |
| `source_file` | 文件名 |
| `course` | 课程 / 项目归属 |
| `page` | 页码或幻灯片页（现有 Markdown 语料统一记为 1；PDF/PPTX 按页抽取） |
| `kp_code` | 按 `resources/kg/kg.json` 概念与文件规则映射的知识点代码列表（至多 2 个，未命中为空） |
| `hash` | 文件 SHA256，增量更新比对依据 |
| `source` | 来源仓库或站点 |
| `license` | 许可证 |
| `doc_version` | 资料版本（分支或文档版本号） |
| `embed_model` / `embed_version` | 向量模型名与版本，换模型可全量重算 |

实测统计与评测明细见 `eval/` 目录下的报告（`eval_report_200.json`、`rejection_report_200.json`、`citation_report_200.json`、`ragas_report_200.json` 等），本节数字随每次重建更新。

新入库的文档由 `packages/rag/ingest.py` 自动写入 `page` 与 `kp_code`；此前已入库的旧数据可执行 `venv\Scripts\python scripts\backfill_meta.py` 回填，不重算向量：当前 1779 块均有 `page`，1755 块有 `kp_code`（24 块未命中概念别名）。

## 五、增量更新

- 比对 `path + SHA256`：未改动 → 跳过（0 秒级）；改动了 → 删除该文件全部旧 chunk 后重算。
- 实测单份文档改动后的增量更新耗时 **约 9 秒**（bge-m3 本地 CPU 推理），满足任务书「单份文档增量更新 ≤30 秒」。
- 回灌导师作答与删除文档后会自动调用 `get_bm25().rebuild()` 刷新内存索引，新内容立即可被稀疏检索命中；向量检索不受影响。
