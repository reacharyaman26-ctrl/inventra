# INVENTRA: Research Methodology

## 1. Research question

How should a firm choose replenishment policies when demand is uncertain and procurement is constrained by available working capital?

The current prototype isolates a tractable single-product setting. It does not yet model endogenous information acquisition or multiple products. Those are possible extensions, not implemented features.

## 2. Data and preprocessing

The initial empirical exercise uses the UCI Online Retail transaction dataset.

The application accepts transaction-level CSV or Excel files and requires the user to map transaction date, product identifier and sales quantity.

It converts dates, coerces quantities to numeric values, removes rows with missing mapped values and retains positive quantities. Transactions are aggregated to daily product-level sales. Missing calendar dates are filled with zero only between the first and last observed transaction for the selected product.

This creates a daily sales series, not a direct measure of unconstrained customer demand. If a product was unavailable, recorded sales may understate demand. The dataset does not provide inventory-on-hand or actual stockout observations.

## 3. Forecasting baselines

The forecasting engine compares six transparent methods:

1. Historical average: the mean of the development sample, held fixed over the test horizon.
2. Seven-day moving average: the mean of the most recent seven observed daily values.
3. Simple exponential smoothing: a recursively updated level with smoothing parameter alpha = 0.2.\n4. Croston's Syntetos-Boylan approximation (SBA) for intermittent demand.\n5. Teunter-Syntetos-Babai (TSB) intermittent-demand smoothing.\n6. Holt linear trend smoothing.

Forecasts are evaluated chronologically using MAE, RMSE and WAPE. WAPE can be hard to interpret when aggregate demand is very low. Large bulk transactions can dominate MAE and RMSE.

## 4. Inventory simulation

The current simulator is a single-product, finite-horizon, lost-sales model.

Let I_t be on-hand inventory at the start of day t, q_t the order placed on day t, D_t realised demand, S_t sales, C_t available cash, c unit procurement cost, p selling price, h daily holding cost per unit and L fixed supplier lead time.

Sales and inventory are updated as:

    S_t = min(I_t + arrivals_t, D_t)
    I_(t+1) = I_t + arrivals_t - S_t

Orders are paid for when placed and cannot exceed the number of whole units affordable from current cash. Orders arrive after the fixed lead time. The model records unfilled demand as lost sales rather than backorders.

The replenishment target is based on forecast demand over the protection period, plus a safety-stock candidate:

    Target_t = Forecast_t × (L + 1) + SafetyStock

The desired order covers the gap between this target and inventory position, including pipeline orders scheduled to arrive within the evaluation horizon. Orders that cannot arrive before the end of the horizon are not placed.

Daily revenue is generated from units sold. Holding costs are charged on remaining on-hand inventory. Terminal wealth is calculated as ending cash plus remaining inventory valued at unit cost multiplied by the user-entered recovery rate.

## 5. Policy selection and evaluation

The optimiser divides the series chronologically:
- first 60%: development history,
- next 20%: validation,
- final 20%: final holdout.

Candidate policies combine each forecasting baseline with a grid of safety-stock levels. The policy is selected using validation data subject to the requested fill-rate target. If no candidate reaches the target, the engine selects the highest-fill candidate, breaking ties by terminal wealth.

The selected forecasting method and safety-stock level are then frozen. The final holdout is simulated once using the full pre-holdout history to initialise forecasting, but the holdout outcomes do not influence the selected policy.

This is a basic holdout design, not a substitute for repeated rolling-origin evaluation. Once a researcher inspects the final holdout and changes assumptions or candidate policies, that period is no longer an untouched test set.

## 6. Interpretation

All financial outputs depend on assumptions supplied by the user. The initial transaction dataset does not contain observed procurement cost, selling price, lead time, holding cost, opening inventory, actual stockouts or cash balances.

Therefore:
- simulated stockouts are not observed stockouts;
- terminal wealth is a model output, not audited profit;
- a selected policy is best only among the tested candidates under the stated assumptions;
- one product and one historical period cannot establish general performance;
- results should not be described as causal effects or guaranteed savings.

## 7. Extensions required for stronger research

Potential extensions include intermittent-demand forecasting and Croston-style baselines; rolling-origin evaluation across several forecast origins; evaluation across a wider and pre-specified set of products; demand-shift and stress-test scenarios; supplier capacity, minimum order quantities and stochastic lead times; credit limits, trade credit and financing costs; multiple products competing for working capital; and explicit value-of-information and endogenous information-acquisition decisions.

These extensions should be added only with corresponding tests and a clearly stated research hypothesis.


## 8. Advanced forecasting and information models

The research workbench includes six one-step forecasting methods:

- Historical average
- Seven-day moving average
- Simple exponential smoothing
- Croston's Syntetos-Boylan Approximation (SBA)
- Teunter-Syntetos-Babai (TSB) intermittent-demand smoothing
- Holt linear trend smoothing

They are compared using expanding-window rolling-origin evaluation. At each origin, only observations before that origin are used to produce the next one-step forecast. MAE, RMSE, WAPE and MASE (when the initial training scale is non-zero) are reported. Croston SBA and TSB are relevant benchmarks for intermittent demand, while Holt's method provides a simple trend baseline. Their inclusion does not imply that they are appropriate for every demand process.

### Gamma-Poisson Bayesian demand benchmark

For integer-valued daily demand, the Bayesian module assumes:

- Daily demand is conditionally Poisson given an unknown rate.
- The unknown rate has a Gamma prior with user-specified shape and rate.
- Conditional daily demand is independent and the underlying rate is constant over the modelled period.

The posterior predictive distribution for aggregate demand over the lead-time protection period is negative-binomial. The selected reorder point is its user-selected service-level quantile. This model does not account for serial dependence, trend, excess zero inflation beyond the Poisson mixture, or regime changes. It should be compared against empirical and intermittent-demand alternatives.

### Bayesian value of sample information

The information-acquisition experiment assumes a Gamma-Poisson prior, a hypothetical sample of daily demand arriving before the ordering decision, and known underage and overage costs. Monte Carlo draws generate latent demand rates, information samples and future demand. A prior-predictive newsvendor decision is compared with a posterior-predictive decision after observing the sample. Gross value of information is the estimated reduction in expected mismatch cost; net value subtracts the user-entered information cost.

This is a controlled theoretical experiment, not evidence that a real supplier, retailer or forecasting provider would deliver the assumed sample quality or price.

### Demand-shift diagnostics

The experiment studio flags rolling means that deviate from an initial baseline by a configurable standardised threshold. These flags are exploratory diagnostics. They are not a formal change-point test, do not establish causality and may be sensitive to outliers and non-stationarity.

## 9. Research exports

The research export workspace produces dataset-profile tables, rolling-origin model score tables, individual forecast predictions and a Markdown research-run snapshot. The user should preserve the raw source data, exact column mappings, product selection, model parameters and all exports to support reproducibility.
