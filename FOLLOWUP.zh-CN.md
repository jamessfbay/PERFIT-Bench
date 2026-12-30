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

## 补充实验：数值问题的同预算重排

基线是上一轮冻结的 ReportIndex，而非原始行检索。候选保留原始前五，再补入深度 12 的匹配项，去重后按是否包含数值稳定重排，截断到基线实际条数。每题展示预算相同，但多做一次查询，未验证延迟收益。只用于数值类问题，不能代替原始来源核验。

开发集上第一版 665/883；修正表格内类似年份的股数被降权后 666/883。固定代码和数据摘要后，使用 [FinQA train.json](https://github.com/czyssrs/FinQA/blob/0f16e2867befa6840783e58be38c9efb9229d742/dataset/train.json) 做补充压力测试。6,251 题中去掉与开发或公开测试分区同文件名、同规范化页面或同规范化问题的 28 题。未隔离发行人，来自同一数据集的训练分区，不是独立盲测。评估前五条是否包含全部标注证据，不评估答案或决策正确性。

| 数据 | 基线 | 数值重排 | 修复 | 退步 |
|---|---:|---:|---:|---:|
| 开发 883 | 603 | 666 | 67 | 4 |
| 补充 6,223 | 4,137 | 4,458 | 394 | 73 |
| 其中表格 3,901 | 2,623 | 2,919 | 296 | 0 |
| 表格与正文 868 | 353 | 352 | 54 | 55 |
| 正文 1,454 | 1,161 | 1,187 | 44 | 18 |

补充集从 66.48% 到 71.64%，提升 5.16 个百分点；1,692 题两版都没找齐。混合题没有净改善，数值可能挤掉单位、定义或限定条件。题组是依据金标的事后统计，不能用于线上路由。保持默认算法不变，下一轮应在新的发行人留出集检验注释保留策略。

将固定版本的 train.json 下载到 data/finqa-train.json，先完成下方开发集复现。在 Rust 1.98 和 Python 环境中运行以下命令。仓库已保存 results/numeric-v1.lock.json，勿重建覆盖；逐题明细留在本地。

```bash
.venv/bin/python numeric_reports.py dev
.venv/bin/python numeric_reports.py stress
.venv/bin/python verify_numeric.py
```

## 表格前文补位实验：暂不启用

在开发集比较不同替换位置后，选择只替换第五位正文。候选必须已命中表格数据行，且前文不在候选中。FinQA 单页适配器把表格前最后一段非空白文本作为前文（末段为空则跳过）。它可能并非表格说明。检索组件只接收页内 ID、表格关系和冻结的候选顺序，不传答案或金标。

| 题组 | 题数 | 数值版 | 补位版 | 修复 | 退步 |
|---|---:|---:|---:|---:|---:|
| 开发 | 883 | 666 | 674 | 9 | 1 |
| 压力测试 | 6,223 | 4,458 | 4,508 | 71 | 21 |
| 其中表格 | 3,901 | 2,919 | 2,919 | 0 | 0 |
| 其中混合 | 868 | 352 | 415 | 71 | 8 |
| 其中正文 | 1,454 | 1,187 | 1,174 | 0 | 13 |
| 与开发及公开测试集发行人代码不同的子集 | 210 | 158 | 157 | 0 | 1 |

沿用已评测的训练分区压力集，不能视为新盲测。最后一行按题目 ID 的首段区分 18 个发行人代码，和上面三类有重叠。1,939 题更换第五位，混合题从 40.55% 到 47.81%，但纯正文下降，其他发行人子集也少一题。金标类型只能用于事后评价，不能用它选择线上算法。

本次事后增加离线筛选规则：总体须有净改善，每个必查分组须有数据且无净退步。该检查不修改 NOX，也不代表生产审批。本次结果为 `hold`。逐题变化见本地 results/context-stress.json 的 before、after、numeric 和 context 字段。

先复现上一节的 numeric-dev 和 numeric-stress，再执行下列命令。context-v1.lock.json 同时固定代码、数据与两份候选列表。只有新实验才在开发集后执行一次 freeze。

```bash
.venv/bin/python -m unittest test_context
.venv/bin/python context_reports.py dev
.venv/bin/python context_reports.py stress
.venv/bin/python check_context.py
# Optional: exit 2 when a group regresses or is missing.
.venv/bin/python check_context.py --require-pass
```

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
