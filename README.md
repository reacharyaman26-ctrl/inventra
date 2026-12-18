# INVENTRA

**Inventory intelligence and working-capital decision support under demand uncertainty.**

INVENTRA is a research prototype for exploring how demand forecasts, replenishment lead times, service targets and limited working capital interact in a single-product inventory system.

> **Research status:** prototype, not a validated commercial optimisation system. Simulated outcomes depend on user-entered assumptions and should not be interpreted as observed savings or guaranteed recommendations.

## Application

- CSV and Excel sales-history upload
- User-selected date, product and quantity columns
- Product-level daily demand aggregation, with zero-sales days inserted only inside the observed date range
- Demand distribution, time-series and weekday analytics
- Expanding-window rolling-origin forecasting benchmark: historical average, 7-day moving average, weekly seasonal naive, four-week same-weekday seasonal average, exponential smoothing, Croston SBA, TSB intermittent-demand smoothing and Holt linear trend
- Cash-funded replenishment simulation with lost sales and fixed supplier lead time
- Candidate safety-stock comparison across eight forecasting methods
- Service-level constrained policy selection
- Validation policy frontier and CSV export

## Research methodology

See the [research protocol](docs/research_protocol.md) for pre-specified hypotheses, data cleaning, validation, robustness and reproducibility rules; [the methodology note](docs/research_methodology.md) for forecasting baselines; and the [dynamic model specification](docs/dynamic_model.md) for the finite-horizon state, Bayesian demand model, liquidity reserve, cash and inventory transitions, information-acquisition decision and assumptions.

## Research evaluation design

The inventory optimiser uses a three-way chronological split:

1. **Development period (first 60%)**: provides the demand history used to construct candidate policies.
2. **Validation period (next 20%)**: compares candidate forecast-method and safety-stock combinations and selects one policy.
3. **Final holdout (last 20%)**: evaluates the frozen selected policy. It is not used to select the policy.

The selected method and safety-stock level are carried into the final holdout without re-optimising the policy. This reduces the direct selection bias that occurs when the same observations are used both to select and report the best policy.

The holdout is still only one historical period. Repeatedly changing assumptions after inspecting its results turns it into another validation set. Stronger empirical evaluation should use rolling-origin testing across multiple forecast origins, multiple products and alternative demand regimes.


## Research-ready extensions

- **Eight-method forecast benchmark:** adds weekly seasonal naive and four-week same-weekday seasonal average baselines to the historical-average, moving-average, exponential-smoothing, Croston SBA, TSB and Holt methods.
- **Prequential uncertainty intervals:** 80% and 95% residual intervals use only errors observed at earlier rolling origins; the first five origins are reserved for calibration. Coverage and interval-origin counts are reported.
- **Final chronological forecast holdout:** method selection uses a training/validation split, then evaluates the selected method on an untouched final period with expanding history. The full-series leaderboard is explicitly exploratory.
- **Demand-pattern classification:** ADI and positive-demand CV² classify each SKU as smooth, intermittent, erratic or lumpy using thresholds 1.32 and 0.49.
- **Cross-SKU empirical study:** selects products using training-window volume, evaluates all eight methods per SKU, and reports within-SKU ranks, Friedman comparison and Holm-adjusted paired Wilcoxon tests when at least three SKUs are available.
- **Dynamic demand robustness:** paired simulations compare Gamma-Poisson, overdispersed negative-binomial and persistent two-state Markov regime-switching demand environments.
- **Explicit liquidity reserve:** the Dynamic Lab enforces a user-set decision-time reserve buffer for procurement and paid information, and supports one-factor reserve sensitivity. The reserve is exogenous, not optimised; holding costs can still reduce cash below it.
- **Supplier performance analytics:** PO-level actual lead times inform a Beta-Binomial posterior reliability estimate, with small-sample warnings.
- **Reproducibility package:** export the dataset checksum, field mappings, data-quality counts, analysis outputs, cross-SKU results and holdout predictions as JSON; experiment ledgers can be exported and re-imported.

## Advanced research modules

- **Multi-product portfolio allocation:** `portfolio_engine.py` and `POST /api/portfolio-optimise` estimate product-level daily demand moments from uploaded sales history and allocate a shared cash budget using a transparent greedy expected-marginal-contribution-per-cash heuristic. The Portfolio Lab supports per-product unit costs, selling prices, opening inventory, lead times, holding costs and salvage values, plus a five-point capital sensitivity frontier. This is a heuristic, not an exact global integer-programming optimum.


- **Rolling-origin evaluation:** expanding-window one-step-ahead backtests with MAE, median absolute error, RMSE, signed bias, residual ACF(1), WAPE, MASE and prequential interval coverage where defined.
- **Intermittent-demand models:** Croston's Syntetos-Boylan approximation (SBA) and Teunter-Syntetos-Babai (TSB).
- **Trend benchmark:** Holt linear trend smoothing.
- **Demand-shift diagnostics:** rolling mean deviations from an initial baseline. These are exploratory flags, not formal proof of a structural break.
- **Bayesian replenishment benchmark:** Gamma-Poisson demand-rate learning with a negative-binomial posterior predictive reorder quantile. Assumes conditionally iid Poisson demand with a constant unknown rate.
- **Endogenous information acquisition experiment:** Monte Carlo Bayesian value-of-sample-information calculation. A hypothetical demand sample updates the Gamma-Poisson posterior before a newsvendor decision; the result is compared with an information-acquisition cost.
- **Dynamic Bayesian inventory baseline:** `dynamic_engine.py` simulates latent Gamma-Poisson demand, posterior-predictive replenishment, fixed-lead-time pipeline orders, an explicit minimum cash reserve, lost sales and optional paid information samples. `compare_information_policies` performs paired-seed Monte Carlo comparisons between information-enabled and no-paid-information policies.
- **Dynamic experiment API:** `POST /api/dynamic-experiment` exposes the paired policy experiment for the web application.
- **Robustness stress suite:** `POST /api/dynamic-stress-test` compares both policies under baseline demand, a 50% midpoint demand shock, a 50% opening-cash squeeze, and a combined shock. The Dynamic Lab includes a stress matrix and an exportable experiment ledger.
- **Capital and lead-time stress testing:** freeze a validation-selected policy and examine simulated fill rate and terminal wealth under alternative cash budgets and lead times.
- **Research exports:** dataset profile, model comparison, forecast-level CSVs, regime diagnostics and a Markdown research-run snapshot.

These are research baselines and controlled experiments. They are not all interchangeable and should not be described as universally optimal. Sales transactions do not reveal inventory availability or unconstrained demand; inventory, costs, prices, lead times and reserves must be supplied or explicitly treated as assumptions. In particular, the Gamma-Poisson models are unsuitable when integer count, conditional independence and stable-rate assumptions are implausible.

## Model outline

The simulator represents a single product with daily demand, lost sales, cash-funded procurement, a fixed lead time and per-unit daily holding costs.

For each day:

- Sales are limited by available inventory.
- Unfilled demand is recorded as lost sales.
- Replenishment is based on a forecast protection-period demand target plus a candidate safety-stock buffer.
- Orders are constrained by available cash and are not placed if they cannot arrive before the end of the evaluation horizon.
- Remaining inventory is assigned a user-specified terminal recovery value.

The candidate policy is selected on validation data subject to the requested fill-rate target. If no candidate meets that target, the engine selects the highest-fill candidate, breaking ties by terminal wealth.

## Important assumptions and limitations

The Online Retail transaction dataset does not contain verified stock on hand, unconstrained demand, supplier lead times, procurement costs, actual stockouts or inventory availability. The optimiser therefore requires user-supplied assumptions for those variables.

Current model scope:

- One product at a time
- Lost sales rather than backorders
- Fixed supplier lead time
- Deterministic forecast-based replenishment
- Cash-paid procurement
- Fixed selling price, unit cost and daily holding cost
- User-defined terminal recovery rate for remaining on-hand inventory

Not currently represented: multiple interacting products, supplier capacity, minimum order quantities, stochastic lead times, trade credit, returns, taxes, variable pricing, perishability, or an exact Bellman-optimal policy. The dynamic Bayesian module includes a heuristic information-acquisition rule and is a Monte Carlo research baseline, not an exact dynamic-programming solver.

Forecast errors can be dominated by rare bulk transactions and abrupt changes in demand. A good result for one product or time window is not evidence of general model superiority.

## Data source

The research dataset used in the initial experiments is the [UCI Online Retail dataset](https://archive.ics.uci.edu/dataset/352/online+retail), containing transaction records from a UK-based online retailer. The dataset is historical and should not be treated as a representative sample of all retail businesses.

## Run locally

```bash
pip install -r requirements.txt
streamlit run app.py
```

## Testing

The inventory engine has unit tests for core accounting behaviour, lead-time handling, policy selection, Bayesian demand modelling, and the dynamic information-acquisition experiment. GitHub Actions runs the tests and compiles the application and engine on pushes to `main`.

```bash
python -m pip install numpy pandas pytest
python -m compileall -q app.py inventra_engine.py dynamic_engine.py backend/main.py
python -m pytest -q
```

## Research integrity

Report all assumptions, data-cleaning decisions, forecast benchmarks, validation rules and out-of-sample results. Distinguish observed sales from latent demand, and simulated stockouts from recorded stockouts. Do not claim global optimality, causal impact or real-world savings from this prototype.


## Hosted research edition

The hosted research edition is live at [inventra-beta-seven.vercel.app](https://inventra-beta-seven.vercel.app). It is operational as a controlled research prototype, not yet a commercial SaaS product. See the [launch-readiness review](docs/launch-readiness.md) for verified checks, known limitations and the gates that remain before customer data or payments should be accepted.

## Web application architecture

The separate premium interface is in \`web/\`. It preserves the original Streamlit research workbench at the repository root and uses the FastAPI adapter in \`backend/\` to expose the existing forecasting and inventory simulation code.

- Frontend: Next.js, React, Tailwind CSS, Recharts
- API: FastAPI, pandas, SciPy
- API endpoints: \`/health\`, \`/inspect\`, \`/analyze\`, \`/optimise\`
- The optimisation endpoint uses a chronological 60% development / 20% validation / 20% final holdout split. Candidate policy selection occurs on validation data; the selected policy is then frozen and evaluated on the final holdout.

See [the web application setup guide](web/README.md). Deployment configuration for the API is provided in \`render.yaml\`.

**Important:** this is a development foundation, not a production SaaS launch. Authentication, tenant isolation, persistent storage, ERP integrations, billing, monitoring and security review remain outstanding. Demo dashboard figures are illustrative. Sales-only datasets cannot establish actual stock-on-hand, service level or working-capital availability.


### Supplier Intelligence

The Supplier Intelligence workspace (`/supplier-intelligence`) analyses completed purchase-order and receipt records to estimate supplier on-time reliability and lead-time variability. Its Beta-Binomial reliability estimate is shrunk toward a visible 90% prior with strength 10 orders. Estimates can be saved locally in the browser and selected in Portfolio Lab. The analysis requires supplier, order date, promised date and actual receipt date columns; one row is treated as one completed PO. Partial receipts and outstanding orders are not modelled.
