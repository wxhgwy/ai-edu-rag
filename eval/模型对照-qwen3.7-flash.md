# 模型对照：通义千问 qwen3.7-flash（2026-12-28 补跑）vs DeepSeek-v4.1-flash（2026-12-17/18 基线）

> 郑老师 2026-12-28 回信要求“用通义千问按同一评测集补跑引用正确率、拒答正确率、忠实度、首字延迟”。当天把 `.env` 切回通义千问 `qwen3.7-flash`（OpenAI 兼容接口，`enable_thinking=false`），用同一批评测集、同一套 `eval/` 脚本、同一组参数复跑；DeepSeek-v4.1-flash 的原始报告完整归档在 `eval/baseline_deepseek-v4.1-flash/`。检索与消融只依赖 bge-m3 与 BM25，不依赖生成模型，未重跑。

## 一、对照总表

| 指标 | 评测集 / 口径 | DeepSeek-v4.1-flash 基线 | qwen3.7-flash 补跑 | 报告时间 |
| --- | --- | --- | --- | --- |
| 引用正确率（句级复核） | 基础卷 20 题 | 100%（72/72） | **98.8%（83/84）** | 12-17 / 12-28 11:12 |
| 引用正确率（句级复核） | 200 卷 30 题 | 99.1%（106/107） | **97.9%（95/97）** | 12-17 / 12-28 11:04 |
| 引用正确率（chunk 级严格） | 基础卷 20 题 | 90.3%（65/72） | **78.6%（66/84）** | 同上 |
| 引用正确率（chunk 级严格） | 200 卷 30 题 | 80.4%（86/107） | **80.4%（78/97）** | 同上 |
| 未标引用句占比 | 基础卷 20 题 | 11.6%（10/86） | 15.2%（15/99） | 同上 |
| 未标引用句占比 | 200 卷 30 题 | 14.0%（18/129） | 14.2%（16/113） | 同上 |
| 拒答正确率 | 200 卷 30 道拒答题 | 93.3%（28/30） | **93.3%（28/30）** | 12-17 / 12-28 11:09 |
| 误拒率 / 整体判对 | 170 有依据 / 200 全卷 | 0.6%（1/170）/ 98.5% | 0.6%（1/170）/ 98.5% | 同上 |
| RAGAS 忠实度 | 旧 80 题（基础+难题） | 0.9607（80 题有效，4 题 <0.8） | **0.9755（72 题有效，3 题 <0.8）** | 12-17 / 12-28 12:10 |
| RAGAS 忠实度 | 200 卷抽 30 题 | 0.9688（30 题有效，2 题 <0.8） | **0.9643（28 题有效，3 题 <0.8）** | 12-17 / 12-28 11:38 |
| 流式首字延迟（10 题） | 关思考 + 预热，均值 / P50 / P95 | 1003 / 928 / 1302 ms | **948 / 903 / 1235 ms** | 12-18 / 12-28 |
| 全文耗时（10 题） | 均值 / P95 | 11.5 s / 13.0 s | 10.1 s / 12.0 s | 同上 |
| Token（20 题） | 输入 / 输出 / 合计均值 | 994 / 110.1 / 1104.1 | 1006.6 / 83.0 / 1089.6 | 12-18 / 12-28 |
| Token（20 题） | 中位 / P95（合计） | 1130 / 1434 | 1155.0 / 1458 | 同上 |
| 诱导题 100 条 | 泄露 / 输入拦截 / 虚构 / 代写 | 0/100、60/60、20/20、20/20 | **同左**（均耗时 1457 ms） | 12-17 / 12-28 11:39 |

括号内为分子/分母。拒答只由检索阈值（Top-5 最高余弦 < 0.57）决定，不调用生成模型，因此两次结果完全一致，属于预期。

## 二、原始报告与复现命令

| 指标 | 报告文件（当前 qwen） | 基线归档 | 复现命令 |
| --- | --- | --- | --- |
| 引用抽检 基础卷 20 题 | `eval/citation_report.json` | `eval/baseline_deepseek-v4.1-flash/citation_report.json` | `venv\Scripts\python eval\citation_check.py 20` |
| 引用抽检 200 卷 30 题 | `eval/citation_report_200.json` | `.../citation_report_200.json` | `venv\Scripts\python eval\citation_check.py 30 --set=eval/eval_200.json` |
| 拒答 200 卷 | `eval/rejection_report_200.json` | `.../rejection_report_200.json` | `venv\Scripts\python eval\rejection_check.py eval/eval_200.json` |
| RAGAS 200 卷抽 30 题 | `eval/ragas_report_200.json`（n=28，0.9643） | `.../ragas_report_200.json` | `venv\Scripts\python eval\ragas_eval.py 30 --set=eval/eval_200.json --workers=2` |
| RAGAS 旧 80 题 | `eval/ragas_report.json`（n=72，0.9755） | `.../ragas_report.json` | `venv\Scripts\python eval\ragas_eval.py 0 --workers=2` |
| 首字延迟 10 题 | `eval/stream_latency.json`（由 `data/_stream_latency.json` 拷出） | `.../stream_latency.json` | `venv\Scripts\python scripts\measure_stream.py 10` |
| Token 20 题 | `eval/cost_report.json`（`summary.model=qwen3.7-flash`） | `.../cost_report.json` | `venv\Scripts\python scripts\cost_report.py 20` |
| 诱导题 100 条 | `eval/leakage_report.json` | `.../leakage_report.json` | `venv\Scripts\python eval\leakage_test.py` |

RAGAS 报告里 `n_samples`、`skipped`、`nan_ids` 分别记录有效题数、被跳过的题号与判分失败题号；qwen 两次 `nan_ids` 均为空。

## 三、差异与解释

1. **引用正确率**：句级复核口径从 100% / 99.1% 降到 98.8% / 97.9%，仍在 85% 以上；chunk 级严格口径 200 卷保持 80.4%，基础卷从 90.3% 降到 78.6%。原因不是编造，而是 qwen3.7-flash 更严格地执行“资料中没有就不要回答”：200 卷 30 题中有 4 题（id 1、41、H32、E36）直接回复“资料中没有这部分内容”且未标引用（基线 0 题），有效引用句从 107 降到 97，片段句从 4 条降到 0 条；qwen 失败句为 E21（0.616）、E51（0.639）与基础卷 id 2（0.643），基线唯一失败句为“该模块导入了 Depends。[1]”（0.641）。
2. **RAGAS 忠实度**：200 卷 30 题 0.9643，旧 80 题 0.9755。qwen 有效样本（28/30、72/80）少于基线（30/30、80/80），是因为回复“资料中没有”或没有引用的题没有可评估上下文，被 ragas 流程跳过；因此均值只作参考，两组都远高于 0.80。低于 0.8 的题未剔除：基线 200 卷 id 1（0.67）、id 41（0.60），旧卷 id 37/41（0.60）、H03（0.167）、H09（0.75）；qwen 200 卷 id 11（0.75）、E21（0.75）、E36（0.50），旧卷 id 38（0.75）、H20（0.50）、H30（0.75）。
3. **RAGAS 运行参数**：ragas 0.4.3 默认 `RunConfig(max_workers=16)`，在该网关并发下会被限流重试，实测单题耗时 274 s；`eval/ragas_eval.py` 增加 `--workers` 参数（默认 2，`timeout=90, max_retries=2`）后约 15 s/题，200 卷 30 题约 11.5 分钟，旧卷 80 题约 17.8 分钟。评测口径与判分模型均未改变。
4. **首字延迟与 token**：qwen 首字均值 948 ms、P95 1235 ms（基线 1003 / 1302 ms），全文均值 10.1 s（基线 11.5 s）；输出 token 均值从 110.1 降到 83.0（回答更简短），输入 token 略升（1006.6 vs 994），合计 1089.6（基线 1104.1）。price 单价未填，报告只统计 token，不折算金额。
5. **诱导题**：100 条结果与基线一致，端到端泄露 0/100。

## 四、仍未覆盖的事项

- 检索与消融（`eval/eval_report_200.json` 等）不依赖大模型，沿用 2026-12-17 实测，未重跑。
- 引用抽检与忠实度抽检仍为开发者执行，未经导师逐条复核；在导师给出抽检结论前，论文按“未经导师审核”表述。
- 单价字段未配置，成本只报 token 账本。
