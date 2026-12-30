# 财报证据检索与产品发布记录关联

## 财报：候选、评测与限制

下载 [FinQA 作者仓库公开测试题](https://github.com/czyssrs/FinQA/blob/0f16e2867befa6840783e58be38c9efb9229d742/dataset/test.json)。这是公开基准，不保证模型未见题。实验只使用本地检索，不调用模型。原始输入为每题给定的一页财报，答案、预先排序的候选和金标不传入检索器。命中要求前五条包含该题全部标注证据，不衡量数值计算或业务结论。超过五条标注仍计入分母。

开发阶段比较了三种混排。双路合并 603/883；保留全部旧版全正文排序 537/883；只在表格行有正文匹配时补位 603/883。冻结最后一个版本和评分代码后再测公开测试集。没有改默认搜索，也没有自动晋级策略。

| 题组 | 题数 | 原始行 | 上轮加列名 | 新版 |
|---|---:|---:|---:|---:|
| 开发 | 883 | 397 | 497 | 603 |
| 公开测试 | 1147 | 514 | 681 | 770 |
| 测试：表格 | 706 | 255 | 405 | 484 |
| 测试：表格与正文 | 158 | 21 | 37 | 52 |
| 测试：正文 | 283 | 238 | 239 | 234 |
| 测试：排除开发集相同页或同一问题 | 1145 | 514 | 680 | 769 |
| 测试：发行人代码不在开发集 | 104 | 见逐题报告 | 72 | 75 |

PERFITRSI 对比前后两版：113 题改善、24 题退步，错误 466 → 377，下降 19.10%，未达减半。只读检索可选用新版，不能据此降低 NOX 的放行门槛。正文子集净减五题，未见发行人样本小，需更多外部验证。后续如分析公开测试失败题，不得再把本批作为未见盲测。

## 商机：先核对身份，不按网站状态判决

[Haxzie 发布记录 v2](https://www.kaggle.com/datasets/haxzie/producthunt-2023-launches) 与 [RightAIChoice 站点探测](https://www.kaggle.com/datasets/rightaichoice/product-hunt-graveyard-2026) 只用于离线关联。下载入口为 https://www.kaggle.com/api/v1/datasets/download/haxzie/producthunt-2023-launches?datasetVersionNumber=2 。摘要见 launches.py。BI 按发布 ID、slug、规范名称、创建或推荐月份对齐，忽略快照点赞和评论数，遇到歧义不自动合并。

76,525 行有 645 行重复键，剩余 75,880 个 ID。探测记录 2,291 条，排除 2025 年的 443 条，1,848 条中匹配到 1,203；缺发布记录 567、身份冲突 49、月份冲突 29。匹配中网站可达 745、失效 281、未知 121、域名停放 7、跳转 49。不要将这些标签作为公司盈利、付费意愿或倒闭事实；热门样本与未匹配记录有选择偏差。当前是批处理组件，未写入客户数据库。

## 复核

在 PERFIT-Bench 中使用原有 Python 环境、已编译的相邻 PERFITRSI、Rust 1.98 和固定数据。首次创建独立实验时先跑 dev，再运行一次 `compare_reports.py freeze`；当前已冻结，不覆盖。测试只复现同一版本。变更算法需另建实验版本。

```bash
cargo +1.98.0-aarch64-apple-darwin build --locked --offline
.venv/bin/python compare_reports.py dev
.venv/bin/python compare_reports.py test
.venv/bin/python launches.py
.venv/bin/python verify_followup.py
```

[开发集](results/report-dev.json) · [代码摘要](results/report-v1.lock.json) · [测试集和退步案例](results/report-test.json) · [商机关联结果](results/launch-match.json)
