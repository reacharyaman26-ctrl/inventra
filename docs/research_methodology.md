# INVENTRA: Research Methodology

## 1. Research question

How should a firm dynamically allocate limited working capital between inventory procurement and demand-information acquisition while respecting a minimum liquidity reserve when demand is uncertain and potentially non-stationary?

INVENTRA is a research prototype. Its components answer different parts of this question: empirical forecasting, cross-SKU generalisation, a capital-constrained dynamic simulation, multi-product allocation and supplier-performance estimation. These components must not be treated as one empirically validated end-to-end system.

## 2. Data and preprocessing

The initial empirical exercise uses the UCI Online Retail transaction dataset. The application accepts transaction-level CSV or Excel files and requires the researcher to map transaction date, product identifier and sales quantity.

The cleaning workflow:
1. Parse dates and coerce quantity values to numeric
2. Exclude invalid dates, missing product identifiers, missing/non-numeric quantities and non-positive quantities
3. Aggregate positive quantities to daily product-level sales
4. Insert zero-sales calendar days only between the first and last valid transaction for each SKU
5. Preserve raw input rows, valid rows, excluded rows, selected field names and date range in the analysis output

This creates a daily sales series, not a direct measure of unconstrained customer demand. If a product was unavailable, recorded sales may understate demand. The transaction data do not provide inventory-on-hand, actual stockout events, procurement cost, selling price, supplier lead time, holding cost or cash balances. Those inputs must be separately supplied or clearly treated as assumptions.

## 3. Demand profile and forecasting

### 3.1 Demand-pattern classification

The Demand workspace reports:
- Average demand interval (ADI)
- Squared coefficient of variation of positive demand (CV²)
- Zero-day share and basic distribution statistics

The descriptive classification uses ADI = 1.32 and CV² = 0.49 thresholds to label demand as smooth, intermittent, erratic or lumpy. Always report ADI and CV² alongside the label. Classification depends on the chosen aggregation frequency and sample window.

### 3.2 Forecast benchmarks

Eight one-step-ahead methods are evaluated:
1. Historical average
2. Seven-day moving average
3. Weekly seasonal naive
4. Four-week same-weekday seasonal average
5. Exponential smoothing
6. Croston SBA
7. TSB intermittent-demand smoothing
8. Holt linear trend

The four-week seasonal average falls back to a seven-day average when fewer than four weekly lags are available, and to a historical average when fewer than seven observations are available.

### 3.3 Rolling-origin metrics and intervals

The rolling-origin evaluation uses an expanding history and one-step-ahead forecasts. Report MAE, median absolute error, RMSE, signed bias (forecast minus actual), lag-one residual autocorrelation, WAPE and MASE where defined. Explain zero-denominator cases and avoid selecting a model using one metric alone.

The forecast export contains every method's prediction at every origin, including date, origin index, actual value, forecast and training-window size.

The 80% and 95% residual intervals are prequential: each interval uses only residuals from earlier forecast origins for that method. The first five origins are reserved for calibration. Report the number of interval origins and empirical coverage. These intervals are exploratory and may be poorly calibrated under structural change or short calibration histories.

### 3.4 Final chronological holdout

For a sufficiently long series, INVENTRA:
- uses an initial training window,
- selects a forecast method on a subsequent validation window,
- evaluates the selected method once on the final chronological holdout using expanding history.

The full-series rolling-origin leaderboard is exploratory. The separate final-holdout panel is the forecast generalisation check. Do not tune against the final holdout; if its results change the method or assumptions, designate a new untouched test period.

## 4. Cross-SKU generalisation

The multi-SKU study:
- requires at least two eligible SKUs with at least 25 calendar observations,
- ranks products by units in each SKU's initial training window (target 60%, minimum 20 observations, leaving at least five validation origins),
- evaluates all eight methods on a chronological validation window for each selected SKU,
- selects a method using validation data only and evaluates that method on a final holdout of at least five observations where available,
- exports validation rows for all methods and holdout rows for the selected method, each labelled by split,
- reports SKU-level demand class, validation winner, validation errors and selected-method holdout errors.

Date ranges and validation-origin counts can differ across SKUs. Compare within-SKU ranks and median errors rather than pooling raw MAE across products with different demand scales.

When at least three SKUs are selected, the workspace reports a Friedman test over SKU-level MAE ranks and paired Wilcoxon signed-rank post-hoc comparisons with Holm family-wise correction. These are exploratory cross-dataset tests, have limited power in small samples and are conditional on the training-window selection rule. They do not establish causal superiority or generalisation to all firms.

## 5. Dynamic inventory and information model

The dynamic engine simulates a finite-horizon, single-SKU, lost-sales system with:
- cash-funded replenishment and a fixed supplier lead time,
- Gamma-Poisson posterior learning under the stationary baseline,
- optional paid demand-information samples,
- a minimum liquidity reserve,
- holding costs, lost sales and terminal inventory recovery.

The minimum reserve is an exogenous decision-time spending buffer. Procurement and paid information are permitted only when the cash remaining after the purchase is at least the reserve. The reserve is varied in one-factor sensitivity experiments, but the current model does not optimise the reserve level. Holding charges can still push cash below the reserve.

The information-enabled and no-paid-information policies are compared using paired Monte Carlo replications with common random-number demand paths. The value-of-information decision is a Monte Carlo heuristic, not an exact Bellman-optimal action.

### 5.1 Demand robustness

The Dynamic Lab includes:
- Gamma-Poisson stationary demand baseline
- Overdispersed negative-binomial demand, with the Gamma-Poisson updating rule retained as a deliberate likelihood-misspecification test
- Two-state Markov regime-switching demand, where low/high states persist with a configurable probability and the high state scales the baseline demand rate

The regime-aware data-generating process does not imply that the policy itself is an optimal hidden-Markov filter. These experiments test a stationary policy under alternative demand environments.

### 5.2 Stress and sensitivity

The stress suite compares baseline demand, a 50% midpoint demand shock, a 50% opening-cash squeeze and a combined shock. These are designed scenarios, not forecasts.

One-factor sensitivity varies opening cash, minimum reserve, information cost, sample days, lead time, service level, Gamma prior parameters and terminal inventory recovery while holding other inputs fixed. Report the exact values, seed and replication count.

## 6. Multi-product portfolio and supplier modules

The Portfolio Lab allocates a shared cash budget across products using a greedy expected-marginal-contribution-per-cash heuristic. It is transparent and bounded, but it is not an exact global integer-programming optimum. Product economics and opening inventory are user-entered assumptions.

Supplier Intelligence estimates supplier on-time reliability from purchase-order records using a Beta-Binomial posterior with prior shrinkage. Small samples are flagged. The current analytics assume one row per completed purchase order; partial receipts and multiple receipt events are not fully represented. Supplier estimates are saved locally in the browser unless separately exported.

## 7. Reproducibility

For every experiment preserve:
- source dataset and SHA-256 checksum,
- selected columns, cleaning counts and date range,
- exact model assumptions, seed and replication count,
- forecast-origin or replication-level CSV,
- paired effect estimates and confidence intervals,
- code version/commit SHA where available,
- experiment-ledger JSON and research-package JSON.

INVENTRA supports research-package export containing dataset checksum, field mappings, data-quality counts and analysis outputs. The Dynamic Lab supports experiment-ledger export and import. Keep the original source dataset separately; the research package does not embed the raw file.

## 8. Interpretation and limitations

- Sales transactions are not verified unconstrained demand.
- Simulated stockouts are not observed stockouts.
- Terminal wealth and policy differences are model outputs, not audited profit or observed savings.
- Cost, price, lead time, holding cost, opening inventory and reserve assumptions must be justified with operational evidence or varied transparently.
- The dynamic information policy is heuristic, and the reserve level is exogenous.
- Supplier posterior reliability requires purchase-order evidence and is not inferred from sales history.
- A selected method or policy is best only among the tested candidates under the stated assumptions.
- Results should not be described as causal effects, guaranteed savings or universal recommendations.

Before beginning the substantive research, freeze the research question, hypotheses, data-cleaning rules, evaluation split, candidate methods, primary metrics and sensitivity ranges in [the research protocol](research_protocol.md).