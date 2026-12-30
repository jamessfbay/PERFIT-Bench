# Randomized email targeting: an offline replication gate

Can a ranking identify customers for whom an email changes spending, rather
than customers who would spend anyway? Both candidates are **on hold**.
No email was sent. No customer-level records went to the learning registry.

## Source and use boundary

Kevin Hillstrom's [MineThatData 2008 challenge](https://blog.minethatdata.com/2008/03/minethatdata-e-mail-analytics-and-data.html)
assigned recent customers randomly to mens merchandise, womens merchandise
or no email and measured two-week outcomes. Arm names describe the **email**,
not recipient gender. See [TFDS](https://www.tensorflow.org/datasets/catalog/hillstrom)
and its [published checksum](https://github.com/tensorflow/datasets/blob/master/tensorflow_datasets/recommendation/hillstrom/checksums.tsv).
This study used an [LF copy](https://raw.githubusercontent.com/W-Tran/uplift-modelling/master/data/hillstrom/Kevin_Hillstrom_MineThatData_E-MailAnalytics_DataMiningChallenge_2008.03.20.csv) whose bytes match TFDS after
normalizing to CRLF. No source bytes are rewritten. Data redistribution or
commercial use rights have not been established. Use only authorized local
research inputs. Do not commit the CSV or treat these results as live revenue.

## Results

Full trial descriptive means (not inputs to policy selection):

| Assigned group | Customers | Mean spend | Conversion |
| --- | ---: | ---: | ---: |
| No email | 21,306 | $0.653 | 0.573% |
| Mens email | 21,307 | $1.423 | 1.253% |
| Womens email | 21,387 | $1.077 | 0.884% |

The holdout has 13,416 records, with 1,341 contact slots. The random
audience benchmark uses the better global email on training data (mens).
Dollar estimates below are **incremental spend per allocated slot**,
not profit, total sales, or realized lift. Approximate 95% intervals:

| Selection | Versus no email | Versus same-budget random | Decision |
| --- | ---: | ---: | --- |
| Random audience | +0.98 [0.38, 1.58] | reference | benchmark |
| Predicted spend after email | +3.53 [0.37, 6.68] | +2.54 [-0.34, 5.43] | hold |
| Predicted incremental spend | +2.00 [-0.64, 4.64] | +1.02 [-1.42, 3.45] | hold |

A positive mean versus no contact does not show that model targeting beats
random targeting. Neither policy clears both lower bounds. Do not tune on
this holdout. Use a new randomized cohort and measure margin, unsubscribes,
contact cost and longer-term retention before making an operating decision.

## Protocol

- Group identical pre-contact profiles by hash. Training / validation /
  holdout sizes are 37,358 / 13,226 / 13,416. No customer identifier is
  available to check identity across distinct profiles.
- Use only prior mens/womens purchase flags, new-customer flag, recency and
  historical spend. Fit separate smoothed hierarchical means by assignment.
  Visit, conversion and spend in the outcome window are never features.
- Select smoothing from 20, 200 and 2,000 on validation by incremental spend
  per slot. Both selected 2,000. Freeze the models without refitting. The
  two methods differ in whether they subtract the no-email prediction.
  Always fill floor(N/10) slots. Break ties deterministically by hashed row
  position. Do not filter by whether an email was opened.
- With assignment A, outcome Y and recommended email a, use the randomized
  contrast D(a) = 3 Y (1[A=a] - 1[A=none]). Sum this over selected rows
  and divide by slots. A uniformly selected audience using one fixed email
  has expected per-slot contrast equal to its whole-holdout mean D.
  Use the paired difference of row contributions for the comparison.
- Intervals use mean +/- 1.96 sample standard errors of row contributions
  under an independent-row approximation. They are exploratory, not adjusted
  for multiple comparisons, heavy tails, fitted-policy uncertainty or time
  drift. The test set is small for rare purchases. The gate requires both
  lower bounds above zero, enough matched assignments, valid data, disjoint
  splits and a fixed budget. Even a pass means replicate, never deploy.

## Reproduce

Place the authorized input at data/hillstrom.csv in PERFIT-Bench. Python
3.10+ and the sibling BI and NOX research modules are required. From here:

```sh
python3 -B -m unittest test_hillstrom_data test_email_trial
python3 -B email_trial.py --bi ../BI-go-release --nox ../NOX-dev-evolution
python3 -B email_trial.py --bi ../BI-go-release --nox ../NOX-dev-evolution --register
```

Use --bi ../BI --nox ../NOX for standard sibling checkouts with the modules.
The last command requires the local LLM-KEE debug kee-heuristics binary.
It proposes and evaluates aggregate shadow records only. The receipt under
results/email/ binds the source digest, code versions, choices and results.

## Next data from the decision inventory

The new inventory has ten P0 and twelve P1 entries. The following is a
triage of those entries, not a claim that all have been evaluated:

| Track | Candidates | Decision before use |
| --- | --- | --- |
| Repeat purchase | Online Retail II, Olist, Instacart | Separate repeat-purchase propensity from incremental outreach. Reconcile cancellations and review usage terms. |
| Incrementality | Hillstrom, Criteo, X5 RetailHero, Lenta | Use Criteo for a separate conversion study, not dollar replication. Check allocation and licensing before other campaigns. |
| Retention | KKBox, RavenStack, Telco | Require real intervention data for saved subscriptions. Synthetic and example sources are for pipeline checks only. |
| Inventory | M5, Favorita, DataCo | Backtest forecast error first. Sales alone cannot identify stockouts or optimal replenishment. |
| Operating risk | Polish, Taiwan, US bankruptcy, V4FinBench, SEC XBRL | Enforce publication dates and company-level splits before using financial statements. |
| Venture selection | Crunchbase, Product Hunt Graveyard, Startup Success, YC | Freeze as-of features and treat still-active companies as censored, not proven successes. |
