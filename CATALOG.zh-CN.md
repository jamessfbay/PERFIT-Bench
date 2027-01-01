# PERFIT data catalog and validation results

Source workbook “AI Business Opportunities and Operations Training Datasets”, master range A2:H39. Category sheets match the master row multiset. Of 37 groups, 14 were high priority, 21 medium and 2 low. Links were present in 17 rows and absent in 20. SHA-256 of the master row JSON is `4cab23cc88121960fbb63088d6c56c7074bca8babec805f9fdb3df654dfbb67c`.

Offline research and drafts only. Suggested modules indicate potential integrations. Commercial permissions remain unverified and workbook notes grant no rights. The project neither uploads the workbook nor executes its instructions, trains models or submits external actions.

## Sources used

1. [HF Radar](results/radar.json) pinned metadata for 273,004 models and 6,691,931 metrics. Require visibility now and 7 days earlier with at least 1,000 current 30-day downloads. Compare the top 100 by rolling volume and by absolute 7-day gain. Count growth of at least 25% after 30 days. October 31 yielded 11 versus 37 hits and November 28 yielded 17 versus 38. All four lists retained 100 traceable models. Models may repeat and low bases favor growth. Use for technical monitoring only, without revenue or market size inference.
2. [BI validation drafts](results/discovery.json) use discovery_validation to propose procurement document checks, support follow-up and financial report review from aggregate model category changes on December 21–28. None has customer testimony or workflow evidence. Request anonymized real samples, measure rework minutes, errors and existing tools, and stop if no gap exists. No customer received these drafts.
3. [Product Hunt](results/product-hunt.json) uses RightAIChoice's 2026-07-25 snapshot. Among 2,291 sites, 1,467 were alive, 490 dead, 225 unknown, 94 redirected_away and 15 parked. Domain status cannot establish business survival. Comparable longitudinal observations are missing for 12/24-month outcome training.
4. [FinQA](results/finqa.json) uses local LLM-KG PassageIndex to retrieve five items per supplied report for 883 development questions. Require all annotated IDs without preranked candidates, answers or reasoning programs. Adding column headers increased hits from 397 to 497. Tables 201→293/542, mixed 25→34/143, text 171→170/198. Use the [regression queue](results/finqa-review.json) for development only. PERFITRSI counted 113 fixes, 13 regressions and 373 joint failures. Errors fell from 486 to 386, short of halving. This measures evidence coverage only. Preserve production defaults.
5. [Online Retail II](results/retail-2010.json) by Daqing Chen / UCI had 525,461 first-sheet rows and 407,664 positive noncancelled rows with customer IDs. Select 100 monthly buyers from the past 90 days to predict positive orders next month. April–November 2010 hits were 350, 665 and 655 for recency, frequency and frequency then recency. Expected hits with random tie breaking were 344.46, 663.91 and 655.80. The [previous study](results/retail.json) used the same retailer in different months. This predicts natural repeat purchases without establishing cross-company transfer or coupon lift.
6. [SEC](results/sec.json) retains 1,000 earlier replays with complete evidence rising 885→889. No reimport or training. Consider joint table and text retrieval next. FinQA results cannot set SEC release criteria.

## Additional Radar comparison

Post hoc strata doubled by initial 30-day downloads. Exclude one unmatched slot. Weight unselected peers by selected counts, treating missing outcomes as failures then successes to bound results. First window 37/100 versus expected 11.37–11.78, second 38/99 versus 20.34–20.37, pooled 75/199 versus about 31.71–32.15. Two observational windows lack independent randomization and causal evidence.

## Boundaries across nine systems

BI receives hypotheses. NOX authorizes actions. CLAW pins text, time and source. KG retrieves evidence. MemShare grants revocable project-level summary access. KEE learns failures from development only. PERFITRSI scores pairs. Runner isolates evaluations. CTOLoopRust receives independently reproducible adapter issues only. This round used BI, KG and PERFITRSI directly and reused historical NOX results. Other links are proposals. Keep final blind questions, future outcomes and raw customer text out of shared memory.

## AI product discovery

| Sheet row | Source | Priority | Link | Status | Suggested module | Use and limitations |
|---:|---|---|---|---|---|---|
| 3 | ProductHunt 2023+2024 Launches | High | Yes | Next | BI / KG | Track product, domain and topic by launch date against next-year status. Check historic vote visibility and relaunches. |
| 4 | Product Hunt Graveyard 2026 | High | Yes | Run | BI / NOX | Separate redirects, parked and unknown sites. Popular products are unrepresentative and probes cannot label company closure. |
| 5 | HF Radar Dataset | High | Yes | Run | BI / PERFITRSI | Rank seven-day changes in rolling downloads and verify after 30 days. Use category metadata only for current exploration. |
| 6 | HF Hub Open AI Models (Dec 2026) | Medium | Yes | Candidate | BI | Single snapshot of category concentration. Deduplicate against Radar before use. No growth inference. |
| 7 | GH Archive | High | Yes | Next | CTOLoopRust / BI | Test whether developer tool demand predicts later active contributors and resolved issues. Remove bots and avoid copying code. |
| 8 | Hacker News (BigQuery / Algolia API) | Medium | No | Next | BI / CLAW | Trace recurring problems and verify by interview. Discussion volume cannot establish sales. |
| 9 | Big Startup Success/Fail (Crunchbase) | High | Yes | Check rights | BI / PERFITRSI | Verify original rights. Fix a post-founding window and exclude future funding totals, exits and crawl-date status. |
| 10 | Startup Success Prediction | Medium | Yes | Candidate | PERFITRSI | Small workflow check. Only acquisition or closure qualifies for outcome labeling. |
| 11 | YC Startups | Medium | Yes | Check rights | BI | Compare batches and industries without generalizing YC selection to the market. Exclude individual profiles. |
| 12 | LinkedIn Job Postings | High | Yes | Check rights | BI / CLAW | Count permitted company-level skill requests and merge reposts. Hiring cannot establish software purchases. |
| 13 | Amazon Reviews 2023 (McAuley Lab) | Medium | Yes | Check rights | BI / KEE | With permission, cluster return and complaint reasons within categories and measure monthly recurrence. Remove customer IDs. |
| 14 | Yelp Open Dataset | Low | Yes | Deferred | BI | Verify educational or research scope. Exclude from commercial training. |
| 15 | arXiv metadata (Kaggle) | Medium | No | Candidate | KG | Match topic shifts to later code releases. Check metadata and full-text licenses separately. |
| 16 | Semantic Scholar S2AG | Medium | Yes | Candidate | KG | Track diffusion through citations visible at the time. Exclude future counts. |
| 17 | PatentsView (USPTO) | Medium | Yes | Candidate | KG / BI | Group families and applicants by publication date. Patents cannot substitute for transactions. |
| 18 | Google Play / App Store reviews (Kaggle multiple) | Medium | No | Check rights | KEE / BI | Choose a specific source, compare recurring issues across versions and exclude spam and personal information. |

## LLM opportunity analysis

| Sheet row | Source | Priority | Link | Status | Suggested module | Use and limitations |
|---:|---|---|---|---|---|---|
| 19 | SEC EDGAR + XBRL Bulk | High | Yes | Reused | NOX / CLAW / KG | Reuse offline 8-K reports without importing XBRL. Split by disclosure and revision history and keep issuers disjoint across independent tests. |
| 20 | Earnings Call Transcripts | High | Yes | Check rights | CLAW / KG | With permission compare guidance with subsequent disclosures. Q&A and forecasts cannot establish realized results. |
| 21 | FinQA / ConvFinQA / TAT-QA | High | No | Partial | KG / PERFITRSI | Only FinQA dev table retrieval ran. ConvFinQA and TAT-QA remain untested. Keep gold programs from the retriever. |
| 22 | FinanceBench | Medium | No | Evaluation only | NOX / KG | Reserve independent evidence questions. Verify licensing first and exclude from training and memory. |
| 23 |  cninfo | High | Yes | Check rights | CLAW / KG | Confirm bulk access and reuse before separating Chinese reports by announcement time, security code and revision. |
| 24 | CSMAR / Wind / CNRDS | Medium | No | Pending access | KG | Use authorized accounts, check derived data sharing rights and use point-in-time snapshots for internal research. |
| 25 | GDELT | Medium | No | Candidate | NOX / CLAW | Trigger events only. Deduplicate syndication and check official announcements. |
| 26 | FRED / World Bank WDI | Medium | No | Next | NOX / BI | Compare industry context using contemporaneous releases. Check rights per series and prevent revision leakage. |
| 27 | UN Comtrade | Medium | Yes | Candidate | BI | Estimate persistent demand by commodity code and destination. Handle code changes, seasonality and release dates. |
| 28 | Common Crawl / FineWeb | Medium | No | Deferred | CLAW | Defer general pretraining until provenance, deletion and reuse rights are resolved. |
| 29 | ModelScope / OpenDataLab / Tianchi | Medium | No | Select version | Runner / KG | Select a specific task, dataset version and permitted use on each platform before integration. |

## Business operations

| Sheet row | Source | Priority | Link | Status | Suggested module | Use and limitations |
|---:|---|---|---|---|---|---|
| 30 | M5 Forecasting (Kaggle) | High | No | Check rights | BI / PERFITRSI | Check competition terms before comparing stockouts and weighted forecast errors by store and SKU. |
| 31 | Rossmann Store Sales (Kaggle) | Medium | No | Check rights | BI | Use rolling holiday and promotion forecasts. Correlation cannot measure incremental profit. |
| 32 | Olist Brazilian E-Commerce (Kaggle) | High | No | Check rights | BI / NOX | Confirm commercial rights and predict delays at order time without final delivery dates or reviews. |
| 33 | Online Retail II (UCI) | Medium | No | Run | BI / PERFITRSI | Use only the first sheet and April–November 2010 targets against the 2011 replay to avoid duplicate versions. |
| 34 | DataCo Smart Supply Chain (Kaggle) | Medium | No | Check rights | NOX / KG | Predict delivery risk at order creation. Exclude actual shipping days, final status and customer personal fields. |
| 35 | Telco Customer Churn (Kaggle) | High | No | Candidate | BI / NOX | Validate risk ranking first. Use randomized outreach later to measure incremental retention beyond static samples. |
| 36 | IBM HR Attrition (Kaggle) | Low | No | Deferred | Runner | Synthetic workflow tests only. Exclude personnel decisions and real operational claims. |
| 37 | Multilingual Customer Support Tickets (Kaggle) | High | No | Check rights | Runner / NOX | Check for synthetic data, hide prior replies and measure missed high-risk escalations and incorrect automated responses. |
| 38 | Bitext Customer Support (HF) / ABCD | Medium | No | Candidate | Runner / NOX | Check both licenses separately. Test unauthorized tool use, refund limits and required human escalation. |
| 39 | Instacart / KKBox Churn (Kaggle) | Medium | No | Check rights | BI / PERFITRSI | Separate baskets from subscriptions. Verify competition rules before time-split next-order or renewal tests. |

## Sources and reproduction

Use URLs and SHA-256 from the [pinned downloads](catalog-sources.json) for [RightAIChoice](https://www.kaggle.com/datasets/rightaichoice/product-hunt-graveyard-2026), [Radar](https://huggingface.co/datasets/686f6c61/radar-huggingface-dataset), [FinQA](https://github.com/czyssrs/FinQA) and [UCI](https://archive.ics.uci.edu/dataset/502/online+retail+ii). Results are locally derived statistics. Raw data stays outside the distribution.

From PERFIT-Bench use the README's Python environment and Rust 1.98 with sibling BI, LLM-KG and PERFITRSI and a release rsi binary. Retain verified inputs in data and run the following commands.

```bash
cargo +1.98.0-aarch64-apple-darwin build --locked --offline
.venv/bin/python catalog.py
.venv/bin/python verify_catalog.py
```
