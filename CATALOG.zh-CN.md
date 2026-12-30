# PERFIT 数据清单与验证结果

来源：AI商机与经营训练数据集清单.xlsx，总表 A2:H39。分类页与总表逐行多重集一致；共 37 组，原优先级高 14、中 21、低 2。17 行有链接，20 行没有。总表数据区内容摘要（行值 JSON 的 SHA-256）：4cab23cc88121960fbb63088d6c56c7074bca8babec805f9fdb3df654dfbb67c。

本轮只做离线研究和草稿。表中的“适用模块”是建议去向，不代表全部已联通。未逐个取得商业使用许可，原表的许可备注不构成授权。项目不上传原表、不运行其中的指令、不训练模型、不提交外部动作。

## 本轮采用什么

1. [HF Radar](results/radar.json)：固定版本 273,004 个模型元数据、6,691,931 条指标。只比较当时及 7 天前均可见且当时 30 日下载量至少为 1,000 的模型。按滚动量和 7 天绝对增量各取前 100，30 天后增长至少 25% 为命中。10 月 31 日为 11 对 37，11 月 28 日为 17 对 38；四份名单均可追踪 100 项。两期可能重复模型，低基数更易增长。只用于技术观察排序，不推导收入或市场规模。
2. [BI 验证草稿](results/discovery.json)：用现有 discovery_validation 接口生成采购文档核对、客服跟进、财报复核三个假设。依据是 12 月 21–28 日模型品类的聚合变化，非客户原话。所有草稿都缺实际工作流证据。验证时先要求匿名真实样本，记录返工分钟数、错误数和已使用工具；没有实际缺口就停止。未向任何客户发送。
3. [Product Hunt](results/product-hunt.json)：RightAIChoice 2026-07-25 快照，2,291 条中 1,467 alive、490 dead、225 unknown、94 redirected_away、15 parked。域名状态不是企业存续状态。无同口径长期观测，不能由此训练 12/24 个月成败模型。
4. [FinQA](results/finqa.json)：本地 LLM-KG PassageIndex 对 883 道开发题的独立报告分别取前五项，判据是人工标注的证据 ID 是否全部入选。不使用预排候选、答案或推理程序。基线 397，表格补列头 497。纯表格 201→293/542，混合 25→34/143，纯文本 171→170/198。[退步队列](results/finqa-review.json)仅供开发。PERFITRSI 配对校验 113 改善、13 退步、373 两者都错，错误从 486 降至 386，未减半。不代表问答准确率，不升级生产默认值。
5. [Online Retail II](results/retail-2010.json)：Daqing Chen / UCI。首表 525,461 行，正数非取消且有客户标识 407,664 行。按过去 90 天有购买的人群，每月选 100 名，预测次月正向订单；2010 年 4–11 月按最近、频次、频次后最近分别命中 350、665、655 次。按并列分数随机打破平局的期望值为 344.46、663.91、655.80。与[旧实验](results/retail.json)同一零售商、不同年月，不是跨企业外推。只能预测自然复购，不能证明发券增收。
6. [SEC](results/sec.json)：保留上轮 1,000 份回放，证据收齐 885→889，未重新导入或训练。把表格与正文联合检索当作下一轮候选，不能把 FinQA 得分直接迁移成 SEC 放行标准。

## Radar 补充对照

事后按起始 30 日下载量分层，每翻倍一档，排除没有对照的一个名额。以入选数量加权相同量级的非入选模型，缺失结果分别按失败、成功算上下界。第一期筛选组命中 37/100，对照期望 11.37–11.78；第二期 38/99，对照期望 20.34–20.37。合计 75/199，对照期望约 31.71–32.15。只有两个观察窗口，不是独立随机试验，不证明因果关系。

## 九系统边界

BI 只接待验证假设；NOX 负责是否允许行动；CLAW 固定原文、时间与来源；KG 提供证据检索；MemShare 按项目授予可撤销的摘要访问；KEE 只从开发集归纳失误；PERFITRSI 做配对评分；Runner 隔离执行评测；CTOLoopRust 只接独立可复现的适配器问题。此次直接调用 BI、KG、PERFITRSI，复用 NOX 历史结果；其余为接入建议。最终盲测题、未来结果和客户原文不得写入共享记忆。

## AI 产品机会发现

| 总表行 | 资料 | 原优先级 | 链接 | 本轮状态 | 适用模块 | 可验证的用途与限制 |
|---:|---|---|---|---|---|---|
| 3 | ProductHunt 2023+2024 Launches | 高 | 有 | 下一批 | BI / KG | 按发布日期存产品、域名和话题，与次年状态关联；核对历史投票可见时点和重复发布。 |
| 4 | Product Hunt Graveyard 2026 | 高 | 有 | 已跑 | BI / NOX | 仅描述网站探测结果，跳转、停放和未知分列。热门产品非市场全体；不能当企业倒闭标签。 |
| 5 | HF Radar Dataset | 高 | 有 | 已跑 | BI / PERFITRSI | 按过去七天滚动下载量变化建观察名单，30 天后核验；类别元数据仅用于当前探索。 |
| 6 | HF Hub Open AI Models (Dec 2026) | 中 | 有 | 备选 | BI | 单期品类集中度快照，先与 Radar 去重，不推断增速。 |
| 7 | GH Archive | 高 | 有 | 下一批 | CTOLoopRust / BI | 验证开发工具需求能否延续到后续活跃贡献者与已解决 Issue；去机器人，不复制仓库代码。 |
| 8 | Hacker News (BigQuery / Algolia API) | 中 | 缺 | 下一批 | BI / CLAW | 提取可追溯的重复痛点，以访谈复核；不要将讨论热度当成交。 |
| 9 | Big Startup Success/Fail (Crunchbase) | 高 | 有 | 待核权 | BI / PERFITRSI | 固定成立后观察窗，剔除未来融资总额、退出状态和抓取日状态，先核原始来源授权。 |
| 10 | Startup Success Prediction | 中 | 有 | 备选 | PERFITRSI | 小样本流程检查，收购或关闭以外的状态不能标负。 |
| 11 | YC Startups | 中 | 有 | 待核权 | BI | 按批次和行业比较，避免以入选 YC 作为全市场基准，不导入自然人档案。 |
| 12 | LinkedIn Job Postings | 高 | 有 | 待核权 | BI / CLAW | 只做获准的公司级技能需求计数，合并转发职位；招聘不是软件采购。 |
| 13 | Amazon Reviews 2023 (McAuley Lab) | 中 | 有 | 待核权 | BI / KEE | 获准后聚类同品类退货或差评原因，跨月复发率评估；移除客户标识。 |
| 14 | Yelp Open Dataset | 低 | 有 | 暂缓 | BI | 教育或研究适用范围需核准，不进商业训练。 |
| 15 | arXiv 元数据 (Kaggle) | 中 | 缺 | 备选 | KG | 论文主题变化与后续代码发布匹配，区分元数据与正文许可。 |
| 16 | Semantic Scholar S2AG | 中 | 有 | 备选 | KG | 按当时可见引用关系追踪技术扩散，不回填未来引用量。 |
| 17 | PatentsView (USPTO) | 中 | 有 | 备选 | KG / BI | 按专利公开日统计同族聚类和申请人，不能替代成交记录。 |
| 18 | Google Play / App Store 评论 (Kaggle 多个) | 中 | 缺 | 待核权 | KEE / BI | 选定明确来源后按版本分析重复问题；排除刷评和个人信息。 |

## LLM 商机分析

| 总表行 | 资料 | 原优先级 | 链接 | 本轮状态 | 适用模块 | 可验证的用途与限制 |
|---:|---|---|---|---|---|---|
| 19 | SEC EDGAR + XBRL Bulk | 高 | 有 | 已复用 | NOX / CLAW / KG | 复用既有 8-K 离线报告；未导入 XBRL。按披露时间和修订链隔离，同发行人不能跨独立测试集。 |
| 20 | Earnings Call Transcripts | 高 | 有 | 待核权 | CLAW / KG | 获准后比较管理层指引与后续披露；问答和前瞻陈述不可作已兑现事实。 |
| 21 | FinQA / ConvFinQA / TAT-QA | 高 | 缺 | 已跑部分 | KG / PERFITRSI | 仅用 FinQA dev 对照表格行检索。ConvFinQA 与 TAT-QA 未运行；不可把金标程序提供给检索器。 |
| 22 | FinanceBench | 中 | 缺 | 评测保留 | NOX / KG | 保留独立证据题；确认许可适用后再评测，不进入训练和记忆。 |
| 23 | 巨潮资讯 cninfo | 高 | 有 | 待核权 | CLAW / KG | 先确认批量获取与再利用权限，再按公告时间、证券代码、修订版号隔离中文财报。 |
| 24 | CSMAR / Wind / CNRDS | 中 | 缺 | 待授权 | KG | 接授权账户，检查衍生数据流转权限，按历史时点快照供内部研究。 |
| 25 | GDELT | 中 | 缺 | 备选 | NOX / CLAW | 仅作事件触发，跨转载来源去重，回到官方公告验证。 |
| 26 | FRED / World Bank WDI | 中 | 缺 | 下一批 | NOX / BI | 以当时公布的数据版本做行业背景对照，按系列核许可，避免宏观数据修订泄漏。 |
| 27 | UN Comtrade | 中 | 有 | 备选 | BI | 用商品编码和目的地估计需求持续度，处理编码变更、季节性、发布时间。 |
| 28 | Common Crawl / FineWeb | 中 | 缺 | 暂缓 | CLAW | 暂不做通用预训练；先解决网页来源、删除和复用权限。 |
| 29 | ModelScope / OpenDataLab / 天池 | 中 | 缺 | 待选版 | Runner / KG | 平台不是固定数据集，确定具体任务、样本版本和允许用途后接入。 |

## 企业经营

| 总表行 | 资料 | 原优先级 | 链接 | 本轮状态 | 适用模块 | 可验证的用途与限制 |
|---:|---|---|---|---|---|---|
| 30 | M5 Forecasting (Kaggle) | 高 | 缺 | 待核权 | BI / PERFITRSI | 按门店 SKU 比较断货与加权预测误差，先确认竞赛数据使用条件。 |
| 31 | Rossmann Store Sales (Kaggle) | 中 | 缺 | 待核权 | BI | 滚动验证节假日与促销期预测；促销相关性不是增量利润。 |
| 32 | Olist Brazilian E-Commerce (Kaggle) | 高 | 缺 | 待核权 | BI / NOX | 按下单时可见字段预测延迟履约，隐藏最终送达日和评价；核实商业使用许可。 |
| 33 | Online Retail II (UCI) | 中 | 缺 | 已跑 | BI / PERFITRSI | 只选首张工作表并以 2010 年 4–11 月为目标月，对照旧 2011 年回放，避免跨版本重复计算。 |
| 34 | DataCo Smart Supply Chain (Kaggle) | 中 | 缺 | 待核权 | NOX / KG | 订单生成时预测交付风险，屏蔽实际运送天数、最终状态及客户个人字段。 |
| 35 | Telco Customer Churn (Kaggle) | 高 | 缺 | 备选 | BI / NOX | 先验证流失风险排序，后续用随机触达实验验证挽留增量，静态样本不能证明挽留效果。 |
| 36 | IBM HR Attrition (Kaggle) | 低 | 缺 | 暂缓 | Runner | 仅作合成流程测试，不做人员决策或真实经营效果证明。 |
| 37 | Multilingual Customer Support Tickets (Kaggle) | 高 | 缺 | 待核权 | Runner / NOX | 核查是否为合成数据，隐去历史回复，评测高风险漏转和错误自动回复。 |
| 38 | Bitext Customer Support (HF) / ABCD | 中 | 缺 | 备选 | Runner / NOX | 分开检查两个语料的许可；测试工具调用越权、退款边界和必要人工升级。 |
| 39 | Instacart / KKBox Churn (Kaggle) | 中 | 缺 | 待核权 | BI / PERFITRSI | 购买篮与订阅分开处理，先核竞赛规则，验证按时间分割的下一单或到期续订。 |

## 来源和复跑

使用 [固定下载记录](catalog-sources.json) 中的地址和 SHA-256；来源为 [RightAIChoice](https://www.kaggle.com/datasets/rightaichoice/product-hunt-graveyard-2026)、[Radar](https://huggingface.co/datasets/686f6c61/radar-huggingface-dataset)、[FinQA](https://github.com/czyssrs/FinQA)、[UCI](https://archive.ics.uci.edu/dataset/502/online+retail+ii)。结果为本地派生统计，原始数据不随代码分发。

在 PERFIT-Bench 目录下，复用 README 中的 Python 环境及本机 Rust 1.98，确保相邻 BI、LLM-KG 与 PERFITRSI 可用，且 PERFITRSI 已有 release 版 rsi。保留 data 中已校验的输入。运行：

```bash
cargo +1.98.0-aarch64-apple-darwin build --locked --offline
.venv/bin/python catalog.py
.venv/bin/python verify_catalog.py
```
