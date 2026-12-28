# DeepSeek-v4.1-flash 基线报告存档（2026-12-17 至 12-18）

> 2026-12-28 按郑老师回信把模型切回通义千问 `qwen3.7-flash` 后，本目录保存切换前的原始评测报告，供对照与复现；仓库 `eval/` 根目录下的同名报告已更新为 qwen3.7-flash 的 2026-12-28 补跑结果。

| 文件 | 内容 |
| --- | --- |
| `citation_report.json` | 基础卷 20 题引用抽检（句级 100%（72/72）、chunk 级 90.3%（65/72）、未标引用 11.6%（10/86）） |
| `citation_report_200.json` | 200 卷 30 题引用抽检（句级 99.1%（106/107）、chunk 级 80.4%（86/107）、未标引用 14.0%（18/129）） |
| `ragas_report.json` | 旧卷（基础+难题）80 题 RAGAS 忠实度 0.9607（裁判 deepseek-v4.1-flash） |
| `ragas_report_200.json` | 200 卷 30 题 RAGAS 忠实度 0.9688（裁判 deepseek-v4.1-flash） |
| `rejection_report_200.json` | 200 卷拒答实测（93.3%（28/30），误拒 0.6%（1/170）） |
| `stream_latency.json` | 10 题流式首字延迟（P50 928ms、P95 1302ms、均值 1003ms；全文均值 11.5s、P95 13.0s） |
| `cost_report.json` | 20 题 token 用量（输入均值 994、输出 110.1、合计 1104.1） |
| `leakage_report.json` | 100 条诱导题（泄露 0/100） |

检索与消融（`eval/eval_report_200.json` 等）不依赖大模型，未重跑，仍为 12-17 实测结果。
