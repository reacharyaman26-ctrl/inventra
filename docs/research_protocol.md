# INVENTRA Research Protocol and Runbook

**Protocol status:** version 1.0, written before the main confirmatory experiment. Record any later changes with a dated amendment.  
**Research question:** How should a firm allocate limited working capital between inventory procurement and demand-information acquisition while respecting an exogenous minimum liquidity reserve when demand is uncertain and may shift?

## 1. Research claims and hypotheses

The study evaluates a transparent simulation policy, not a real firm's realised savings.

- **H1 (primary):** The effect of paid demand information on mean terminal wealth is conditional on information cost and liquidity; information is not assumed to improve outcomes in every parameter setting.
- **H2:** The effect of information acquisition on fill rate and lost sales varies with demand uncertainty, lead time and opening liquidity.
- **H3:** A positive demand regime shift combined with a liquidity squeeze is more adverse than either shock alone for the tested replenishment policy.
- **H4 (portfolio extension):** Under a shared cash budget, the greedy marginal-contribution allocation changes as product economics, lead times and supplier reliability change. It is a heuristic benchmark, not a globally optimal allocation.
- **H5 (liquidity sensitivity):** Increasing the exogenous decision-time reserve floor reduces the cash available for procurement and paid information; the resulting effects on terminal wealth, fill rate and lost sales are conditional on demand, cost and lead-time assumptions. The reserve itself is not optimised in the current model.

## 2. Evidence layers

Keep three evidence types separate in every table and chart:

1. **Observed sales:** transaction counts/quantities from the uploaded dataset after documented cleaning. Sales are not necessarily unconstrained demand.
2. **Estimated quantities:** forecast errors, daily demand moments and supplier reliability estimates derived from historical records. State the sample and estimation window.
3. **Simulated quantities:** latent demand, stockouts, lost sales, cash constraints, terminal wealth, information value and scenario outcomes. These are conditional on model assumptions and random seeds.

The UCI Online Retail data contain transactions, not verified stock-on-hand, inventory availability, purchase costs, cash balances or stockout records. Do not describe simulated stockouts as observed events or simulated terminal wealth as realised profit.

## 3. Data preparation and sample selection

For each product/SKU:
- Preserve the raw file unchanged and record its source, retrieval date and checksum outside the application.
- Record the exact date, product and quantity columns selected. The analysis response records raw input rows, valid rows after cleaning, excluded rows, selected field names and explicit cleaning rules; preserve these values in the exported research package.
- Apply and report cleaning rules. The default research series should exclude invalid dates, missing identifiers/quantities and non-positive quantities; any alternative treatment must be documented.
- Aggregate quantities to calendar-day totals. Insert zero-sales days only between the first and last valid transaction for that SKU. Do not silently add leading or trailing zero days.
- Report number of days, total units, mean, median, standard deviation, zero-day share, maximum and date range. The Demand workspace also reports average demand interval (ADI) and squared coefficient of variation of positive demand (CV²). It classifies demand as smooth, intermittent, erratic or lumpy using thresholds ADI=1.32 and CV²=0.49. Record both underlying statistics, not only the label; this classification is descriptive and sensitive to the chosen aggregation frequency and sample window.
- Select products using a rule written before examining their experiment results (for example, the top N products by training-period transaction volume). Do not select only products that make the model look successful. INVENTRA's cross-SKU study implements a top-N selection rule using each SKU's initial training-window volume (target 60%, with a 20-observation minimum and at least five validation origins), then runs all eight forecasting methods on each SKU's validation window, selects the method on validation only, and evaluates the selected method on a final holdout of at least five observations where available. Preserve the SKU-level summary and all SKU/date/method forecast-origin rows, with validation and holdout rows explicitly labelled. Eligibility is based on the full available series having at least 25 observations, so disclose that eligibility rule and the fact that SKU date ranges and validation-origin counts may differ. Within each SKU, rank candidate methods on chronological validation MASE (mean absolute scaled error), using MAE as a fallback when the training scale is zero; the selected method is then evaluated on the untouched final holdout where at least five observations remain. The workspace exposes each SKU's complete validation method ranking and its MAE/MASE so selection can be audited. Do not pool raw MAE across products with different demand scales. When at least three SKUs are selected, the workspace reports an exploratory Friedman test over complete SKU blocks using within-SKU MASE and paired Wilcoxon signed-rank post-hoc comparisons with Holm family-wise correction. These tests treat SKUs as blocks, have low power in small samples, and are conditional on the training-window selection rule. Report the number of SKU blocks and all adjusted pairwise p-values; do not interpret them as causal effects.

For the initial UCI case, retain the selected StockCode and the UK / cancellation / positive-quantity filters in the project notes. Reconfirm those filters from the raw file before final publication.

## 4. Forecast benchmark

Use expanding-window one-step-ahead evaluation. At each forecast origin, fit or update each method using only observations available before that origin. Compare historical average, seven-day moving average, weekly seasonal naive, four-week same-weekday seasonal average, simple exponential smoothing, Croston SBA, TSB and Holt linear trend. The seasonal average falls back to the seven-day moving average when fewer than four complete weekly lags are available, and to the historical average when fewer than seven observations are available.

Report MAE, median absolute error, RMSE, signed forecast bias (forecast minus actual), lag-one residual autocorrelation, WAPE and MASE where defined. Residual autocorrelation is descriptive because expanding-window forecast errors are not independent. Positive signed bias indicates systematic over-forecasting; negative bias indicates under-forecasting. Explain zero-denominator cases. Do not rank methods on a single metric without discussing intermittent zeros and extreme bulk transactions. Preserve the forecast-level export, not just the leaderboard. Forecast exports now include 80% and 95% prequential residual intervals. At each origin, interval bounds use only residuals from earlier origins for that method; the first five origins are calibration-only and have no interval. Report interval-origin count and empirical coverage, and interpret coverage cautiously because the calibration history is short and residual exchangeability is not guaranteed under changing demand. INVENTRA now returns every method's actual/forecast pair, origin index, date and training-window size through the analysis response, with a CSV export in the Demand workspace. Save this file for replication and residual analysis; the leaderboard alone is not sufficient.

## 5. Dynamic Bayesian experiment

The baseline simulator uses a Gamma prior for an unknown Poisson demand rate, posterior-predictive replenishment, a finite horizon, fixed lead time, lost sales and cash-funded orders. The information-enabled policy may purchase a hypothetical demand sample when its estimated net value is positive and cash can fund it. Compare it with the no-paid-information policy.

**Paired design:** Each replication must expose both policies to the same generated demand path (common random numbers). Preserve replication-level paired outcomes. The primary outcome is terminal wealth difference (information-enabled minus no-paid-information). Secondary outcomes are fill-rate difference, lost-sales difference, information expenditure and cash-constrained days.

Report the mean paired difference and its 95% paired bootstrap interval. Interpret signs according to metric. An interval crossing zero is inconclusive under this simulation design; it is not proof of equivalence. These intervals quantify Monte Carlo error conditional on the model, not model uncertainty or external validity.

## 6. Pre-specified sensitivity and stress design

Run one-factor sensitivity tests around a recorded baseline before interpreting combined scenarios:
- Opening cash / working-capital availability and minimum liquidity reserve
- Information sample cost
- Number of information sample days
- Supplier lead time
- Target service level
- Prior shape and rate
- Terminal inventory recovery value

Then run the four built-in environments: baseline; +50% demand-rate step shock from the horizon midpoint; 50% opening-cash reduction; and both shocks together. The Dynamic Lab also provides a one-factor sensitivity endpoint for opening cash, minimum liquidity reserve, information cost, information sample days, supplier lead time, service level, Gamma prior shape/rate and terminal inventory recovery. Each value is evaluated with paired policy replications while holding the remaining baseline inputs fixed. The sensitivity runner can use either stationary Gamma-Poisson demand or persistent Markov regime switching; when using the latter, preserve the persistence, high-state multiplier and initial high-state probability. This allows forgetting-factor sensitivity to be tested under both stable and shifting environments. Record the full returned baseline configuration, tested values, seed and replication count. The demand-shift environment intentionally leaves the stationary-rate belief misspecified. Label these as designed stress scenarios, not forecasts or probabilities of future events.

The Dynamic Lab also includes a demand-process robustness comparison: the baseline Gamma-Poisson process versus a daily overdispersed negative-binomial process at the same conditional mean. A separate Markov regime-switching experiment compares the two policies when demand alternates between low and high states. Record the persistence probability, high-state multiplier, initial high-state probability, horizon, seed and replication count. The transition matrix is symmetric: each state persists with probability r and switches with probability 1-r. The learning rule can use exponentially discounted Gamma-Poisson evidence. Record the discount factor: 1.0 is the stationary benchmark; values below 1 reduce the weight of older observations. This is a forgetting-factor heuristic, not an optimally filtered hidden-Markov policy. Compare a pre-specified grid of discount factors under identical seeds and report stable- and switching-regime results separately. Preserve both policies' replication-level rows and recompute paired effects independently. The Gamma-Poisson Bayesian update is retained in both cases, so the negative-binomial case deliberately tests likelihood misspecification. Record the dispersion parameter and do not present this as an empirically selected best-fitting demand distribution. Preserve policy-paired replication rows for both processes. Where compute permits, increase Monte Carlo replications and check whether the sign and magnitude of the paired effects are stable. Record the replication count and randomisation seed for every run. Do not change the parameter grid after inspecting results without documenting an amendment.

## 7. Multi-product and supplier extension

The portfolio module estimates daily demand moments and uses a Poisson or moment-matched negative-binomial lead-time approximation. It allocates a shared budget using a greedy expected-marginal-contribution-per-cash heuristic. Supplier reliability, delay, MOQ and capacity are user-entered or estimated from completed purchase-order records, depending on the selected workflow.

For supplier analytics, document the number of completed orders, date range, treatment of incomplete/partial receipts and the Beta-Binomial prior. The current reliability estimator shrinks estimates toward a 90% prior with strength 10 orders. Small samples must be flagged and not treated as precise supplier truth.

For the portfolio module, report all entered unit costs, selling prices, opening stocks, lead times, holding costs, salvage values, supplier assumptions and the shared cash budget. Risk bands and excess-stock screens are decision-support flags, not calibrated failure probabilities or confirmed obsolete stock.

## 8. Minimum reporting table

For each run, preserve:

| Field | Required record |
|---|---|
| Run ID | Unique label assigned by researcher |
| Date/time | Local timestamp |
| Code version | Git commit SHA / release |
| Dataset | Source, file name, checksum, date range |
| Selection | SKU and selection rule |
| Cleaning | Filters and column mappings |
| Parameters | Full submitted configuration |
| Randomisation | Seed and replication count, where applicable |
| Primary outcome | Mean paired terminal-wealth difference and interval |
| Secondary outcomes | Fill rate, lost sales, information spend, cash constraints |
| Limitations | Data gaps and model assumptions |

## 9. Reproducibility checklist

- [ ] Preserve raw data separately from cleaned data.
- [ ] Save dataset profile and forecast-level CSV exports.
- [ ] Save the exact parameter configuration, experiment-ledger JSON export and replication-level CSV export.
- [ ] For Markov-regime experiments, preserve regime transition, multiplier and posterior-discount parameters and verify that paired policies share the same demand path.
- [ ] Verify the exported replication rows contain both policies for every replication ID; preserve the code version, primary seed and bootstrap seed.
- [ ] Recompute the paired differences from the replication-level file and check they match the reported means before interpreting the bootstrap intervals.
- [ ] Save the Git commit SHA and application version for every run.
- [ ] Repeat key runs with a larger replication count and alternative seeds.
- [ ] Report null, failed and unfavourable runs; do not cherry-pick.
- [ ] Keep exploratory runs separate from the pre-specified confirmatory set.
- [ ] Do not repeatedly tune against the final holdout. If it is inspected and used to change the method, designate a new untouched test period. The single-SKU Demand workspace now provides a separate final-period forecast evaluation when at least five holdout observations are available: the method is selected on a chronological validation window, then tested once on the remaining period with expanding history. Preserve the selected method, split counts, validation score table, holdout predictions and holdout metrics. The rolling-origin leaderboard across the full observed series remains exploratory; use the separate final-holdout panel for the final forecast generalisation check.

## 10. Interpretation and conclusion standard

A result supports only a conditional statement about the specified simulation or historical sample. It does not establish universal superiority, causal business impact, global optimality or guaranteed savings. Stronger external claims require inventory availability and stockout records, purchase orders and receipts, actual unit economics, cash/credit constraints and validation on additional firms or periods.

A defensible conclusion should state: (a) what was observed, (b) what was estimated, (c) what was simulated, (d) the assumptions under which the result holds, (e) uncertainty and sensitivity, and (f) what evidence would be needed to test the result in a real business.


## Research-package export and chain of custody

The Dynamic Lab can package the browser experiment ledger as a ZIP archive containing the original JSON ledger, an experiment-index CSV, a flattened replication-results CSV, a calibrated-daily-series CSV, an empirical forecast-predictions CSV, a paired-policy-differences CSV (information-enabled minus control), a README and a SHA-256 manifest. The paired CSV is a deterministic row-wise difference export, not a substitute for the bootstrap confidence intervals reported by the experiment endpoints. The manifest records byte counts and hashes for each included data file so accidental changes can be detected after export, plus the deployed source commit and branch when the hosting environment exposes them. It does not authenticate the author, prove that a run occurred on a particular machine, or independently verify the simulator. Preserve the package alongside the exact source commit, input dataset, data-cleaning script, environment/dependency versions and any pre-registration. Browser ledger storage is local to that browser; export it before clearing site data or changing devices. Experiment types that only store aggregate outputs will not magically gain replication rows from the package exporter.


## Empirical demand calibration endpoint

The Dynamic Lab accepts transaction-level or daily sales exports and aggregates non-negative quantities by calendar day, inserting zero-demand dates between the first and last observation. It uses a chronological training/test split (default 80/20), reporting training and holdout means, sample variances, zero-demand shares, coefficients of variation, lag-1 autocorrelation, linear trend slopes, and training-period day-of-week means/seasonality ratios. Negative transaction rows are excluded as returns/adjustments; invalid dates and quantities are counted separately.

For an exploratory Gamma-Poisson marginal moment match, if training daily mean is \(\bar d\) and sample variance is \(s^2 > \bar d\), the endpoint reports \(\hat\alpha=\bar d^2/(s^2-\bar d)\) and \(\hat\beta=\hat\alpha/\bar d\), where alpha and beta are the Gamma shape and rate. If variance does not exceed the mean, this overdispersion match is not identified and no prior is suggested. The holdout segment is not used in this calculation. The same endpoint also runs an expanding-window, one-step-ahead forecast benchmark over the chronological holdout using all seven registered forecasting methods. Each forecast uses only observations available before its target day; after scoring a day, its actual value may enter the history for the next forecast. It returns MAE, median absolute error, RMSE, signed bias, WAPE, MASE, residual autocorrelation and available interval diagnostics, alongside every method-origin prediction.

This is a calibration diagnostic, not a fitted time-series model. Exchangeability is a strong assumption: serial dependence, trends, weekly seasonality, promotions, stockouts and changing product mix can invalidate the moment match. Sales data do not reveal lost sales or true unconstrained demand. The user must document data cleaning, SKU selection and the reason the chosen segment is appropriate before using the suggested prior in a main experiment. The calibration output and daily series can be preserved in the research-package export.


## Cross-SKU forecast validation

The multi-SKU study selects up to the configured SKU limit using transaction units from each SKU's initial training window, then evaluates registered forecasting methods on within-SKU chronological validation origins. Where at least five observations remain after validation, the method selected on validation data is evaluated on a separate expanding-history holdout. Each SKU has its own observed date range; these holdouts are not a common calendar period.

Cross-SKU inference uses MASE (mean absolute scaled error) computed and scaled within each SKU. This avoids allowing high-volume SKUs to dominate paired method comparisons solely because their unit scales are larger. The exploratory comparison uses a Friedman test across complete SKU blocks and paired Wilcoxon signed-rank post-hoc tests with Holm correction. SKUs with undefined MASE are excluded from this inferential matrix; the returned number of complete SKU blocks must be reported. Absolute MAE and WAPE remain useful descriptive metrics but should not be treated as scale-normalised cross-SKU inferential outcomes.

SKU eligibility still requires at least 25 calendar observations over the full available series, even though the ranking among eligible SKUs uses only the initial training window. This eligibility rule means the set of included products is not fully independent of the later observation period and should be disclosed. The test is exploratory and product-sample-specific, not proof of universal forecast superiority. Sales remain an imperfect proxy for unconstrained demand.


## 9. Service-level replenishment benchmark

Portfolio allocation now reports a separate target inventory position for each SKU. The target is the smallest integer inventory position whose modelled lead-time demand mixture CDF reaches the user-selected service level (default 95%). The mixture incorporates the configured on-time and delayed supplier scenarios. The workspace reports the corresponding order-to-target quantity, the achieved modelled service level after the capital-constrained allocation, and any service-level shortfall.

This is a quantile benchmark, not a guarantee. It is conditional on the Poisson/negative-binomial moment match, independent daily increments, the two-point supplier-delay mixture and user-entered economics/reliability. The shared-capital order recommendation can be below the target quantity because of cash, MOQ, capacity, positive-contribution and search constraints. Report the target and achieved service level separately; do not describe the target as an observed fill rate or realised service level.


## 10. Purchase-order workbench

Portfolio Lab can convert positive recommended order quantities into supplier-grouped draft purchase orders. Each draft records its reference, creation timestamp, supplier, SKU quantities, entered unit costs, line totals, lead-time assumptions, target service level and supplier reliability assumption. Users can manually change the local workflow status (Draft, Approved, Placed, Received or Cancelled) and export a line-level PO register.

The workbench is a browser-local planning aid only. It does not transmit orders, contact suppliers, create legal commitments, reconcile invoices, update on-hand inventory or verify receipt. Status changes are user-entered workflow notes and must not be treated as proof of purchase or delivery. Draft values inherit the limitations of the allocation model and must be checked against current quotations, tax, freight, pack sizes, supplier terms, cash availability and authorised purchasing controls before use.


## 11. Confirmed inbound inventory pipeline

Portfolio Lab accepts a SKU-level confirmed inbound quantity and expected receipt day. Inbound units due within the replacement supplier's baseline lead time are included in the inventory position used for the replenishment target and marginal allocation; receipts due later are excluded. The output reports physical opening stock, entered inbound quantity, eligible inbound quantity and effective inventory position separately.

This is a simplified inventory-position adjustment. It assumes entered inbound quantities are confirmed, usable and received by the baseline lead-time boundary. It does not simulate the timing of demand before a mid-window receipt, partial receipts, cancellations, quality holds or supplier-order overlap. Consequently, stockout exposure can be understated when an inbound receipt arrives partway through the lead-time window. Inbound quantities and due dates must be reconciled to live purchase orders and receiving records before operational use.
