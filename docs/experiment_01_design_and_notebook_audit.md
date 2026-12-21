# Experiment 01: Working Capital, Replenishment and Service Performance

Protocol status: design document; not an executed experiment.
Version: 1.0
Prepared: 2026-12-21

## 1. Research question

How does available opening working capital affect replenishment, simulated service performance and terminal simulated wealth when the demand series, inventory policy, product economics and supplier lead time are held constant?

The first experiment is deliberately narrow. It tests the working-capital mechanism for one pre-selected SKU before expanding to a multi-SKU portfolio.

## 2. Data and evidence boundary

- Source: UCI Online Retail, dataset 352.
- Initial market/sample restriction: United Kingdom.
- Product for the first planned run: StockCode `22197`.
- Source fields: InvoiceNo, StockCode, InvoiceDate, Quantity, UnitPrice, Country, plus descriptive fields used for cleaning.
- Exclude cancellation invoices (InvoiceNo begins with C), non-positive quantities, non-positive unit prices, and missing product identifiers/descriptions.
- Aggregate retained units by calendar day and SKU. Reindex the selected SKU to a complete daily calendar and fill dates with no recorded sales with zero.
- Record raw file SHA-256, exact row counts at every cleaning stage, date range, SKU observations and all exclusions in the run manifest.

The transaction file does not report stock-on-hand, inventory availability, supplier lead times, unit acquisition costs, cash balances or unmet demand. Consequently:
- Daily recorded units sold are an observed-sales proxy, not verified unconstrained demand.
- Stockouts, lost sales, inventory, procurement, cash constraints, holding costs and terminal wealth are simulated outputs.
- Purchase cost, selling price, holding cost, opening inventory and lead time are illustrative assumptions unless independent operational evidence is supplied.
- This experiment cannot establish realised retailer profit, actual stockouts or causal effects in real businesses.

## 3. Sample and time split

The notebook export previously recorded 374 daily observations for SKU 22197, from 2010-12-01 through 2011-12-09, with an 80/20 chronological split (299 training observations and 75 test observations, 2011-09-26 through 2011-12-09). These counts must be recomputed from the exact workbook used for the final run; they are not hard-coded truths.

Recommended data partitions:
1. Training: earliest 60% of daily observations. Fit forecasting procedures and estimate any demand-process parameters.
2. Validation: next 20%. Select forecasting method and any policy tuning.
3. Final holdout: latest 20%. Evaluate once after the policy and parameters are frozen.

If the existing 80/20 split has already been inspected repeatedly while changing methods, it is no longer an untouched confirmatory holdout. In that case, use a new later holdout if additional data become available, or describe the existing period as exploratory and avoid confirmatory claims.

The SKU selection rule must be stated before inspecting holdout performance. Do not choose the SKU because it produces a favourable result.

## 4. Policies and comparisons

Primary comparison:
- Cash-constrained policy: same replenishment rule, but each order is capped by available cash.
- Unconstrained reference: identical replenishment rule and information set, with the cash cap removed.

Secondary comparison:
- Fixed forecasting baselines: last-observation naive and trailing seven-day moving average.
- Exponential smoothing may be included only if fitted on training/history available at each decision point and selected on validation data.

Keep the forecast method, order-up-to rule, lead time, opening inventory, unit economics, demand path and review schedule identical between each paired constrained/unconstrained comparison. Only the cash constraint changes.

At each daily review:
1. Receive purchase orders whose scheduled arrival date is today.
2. Construct the forecast using observations available strictly before today's demand is observed.
3. Forecast the protection period: lead time plus one review interval.
4. Calculate target stock as the ceiling of forecast protection-period demand plus pre-specified safety stock.
5. Calculate inventory position as on-hand inventory plus outstanding pipeline orders.
6. Calculate desired order as max(0, target stock minus inventory position).
7. For the constrained policy, cap the order at max(0, floor(available cash / unit purchase cost)). The unconstrained reference does not apply this cap.
8. Place the order with the stated lead time.
9. Serve the day's recorded-sales proxy from on-hand inventory only. Do not use an order placed today to serve today's demand if it has not arrived.
10. Record units served, unmet-demand proxy, cash flow, holding cost, inventory and pipeline.

Define clearly whether suppliers are paid when orders are placed or received. The earlier notebook deducted cash at order placement and included in-transit units in terminal inventory value. Retain that convention only if it is explicitly declared; otherwise implement payment and ownership at receipt consistently.

## 5. Illustrative economic assumptions

The earlier notebook used:
- Opening inventory: 300 units.
- Supplier lead time: 3 days.
- Unit purchase cost: £1.00.
- Selling price: £1.79.
- Daily holding cost: £0.05 per unit remaining after sales.
- Opening cash scenarios proposed for this experiment: £100, £250, £500, £1,000 and £2,500.

These are modelling assumptions, not values observed in UCI Online Retail. Freeze them before the confirmatory run and add sensitivity ranges. The opening cash levels should be checked against the chosen unit cost and opening inventory so that all scenarios are economically interpretable.

## 6. Outcomes and definitions

Primary outcome:
- Fill rate = units served / recorded-sales-proxy units over the evaluation period.
- Also report unmet-demand-proxy units as a raw count. Do not label them observed stockouts.

Secondary outcomes:
- Recorded-sales-proxy units, simulated units served and simulated unmet-demand-proxy units.
- Ending on-hand inventory and ending pipeline units, reported separately.
- Total procurement spending.
- Total sales revenue under the simulated served-units rule.
- Total holding cost.
- Ending cash.
- Terminal simulated wealth.

Suggested terminal simulated wealth definition:
- If orders are paid at placement and the business owns in-transit goods: ending cash + (ending on-hand units + pipeline units) × unit purchase cost.
- If orders are paid only at receipt: reflect unpaid purchase commitments separately and do not count unowned pipeline as an asset.
- State the accounting convention in every output export.

A cash-constrained period is a review date where the desired order exceeds the affordable order. Count these periods and total units of foregone procurement.

## 7. Analysis plan

For each capital level, report the constrained policy and paired unconstrained reference on the exact same holdout series. Calculate paired differences in fill rate, unmet-demand-proxy units, ending cash and terminal simulated wealth.

Do not present five capital levels as five independent replications. They are scenarios applied to one historical sequence. Report the scenario table directly.

Robustness:
- Vary unit purchase cost, selling price, holding cost and lead time over pre-specified plausible ranges.
- Vary opening inventory and safety stock.
- Compare naive and moving-average forecasts; evaluate any additional model only on validation data.
- Use a block bootstrap or a clearly specified stochastic demand generator estimated only from training data if uncertainty intervals are required. Use common random demand paths for paired policy comparisons and save every replication-level row.
- Do not resample individual days independently if doing so destroys meaningful serial dependence; justify the block length.
- Retain all seeds, failed runs and protocol deviations.

## 8. Audit findings from the earlier notebook export

The saved notebook export is useful exploratory work, but its results should not be presented as final research findings yet.

1. **SKU and variable consistency:** the notebook includes an earlier simulation for SKU 85099B and later work for SKU 22197. It also switches among `data`, `demand`, `product_data`, `split`, and different forecast helper functions. Rebuild the pipeline from one canonical selected-SKU dataframe and one configuration object.
2. **Split consistency:** calculate training, validation and test indices once from the final daily series. Do not reuse a split derived from a different series or a pre-reindexing dataframe.
3. **Forecast convergence is not forecast quality:** the reported exponential-smoothing optimizer converged with a smoothing level close to zero. That effectively gives a near-constant level forecast. Convergence alone is not evidence that the method predicts well; compare validation errors and inspect residuals.
4. **Sales are not necessarily demand:** recorded sales can be censored by unavailable inventory. Without stock records, the experiment uses a sales proxy and cannot identify actual lost demand.
5. **Initial inventory is an assumption:** opening inventory of 300 units is not derived from the transaction dataset. Report it as a scenario parameter.
6. **Pipeline accounting:** the earlier corrected simulation adds in-transit units to terminal wealth while deducting cash at order placement. This is internally consistent only under an explicit ownership/payment assumption. Document it and report pipeline separately.
7. **Monte Carlo language:** replaying one fixed historical test path is a deterministic scenario, not 500 independent replications. Replications require a pre-specified stochastic or resampling design and saved random paths.
8. **Holding cost:** state whether it is charged on ending on-hand inventory each day, average inventory, or another basis. Do not change this convention between policies.
9. **Forecast information timing:** at each decision point, use only past observations. Document whether today's demand is known before the order decision. The proposed policy assumes it is not.
10. **No policy tuning on final holdout:** safety stock, forecast choice, and other parameters must be chosen on training/validation data only.

## 9. Required run outputs

Every run should create:
- `run_manifest.json`: source URL, file checksum, code commit, timestamp, configuration, seed, software versions and protocol version.
- `cleaning_audit.csv`: counts before and after every filter.
- `daily_sku_demand.csv`: date and daily recorded units for the selected SKU.
- `daily_policy_trace.csv`: one row per day, policy and capital scenario, including opening inventory, pipeline, forecast, target stock, desired order, affordable order, arrivals, proxy demand, units served, unmet-demand proxy, cash and costs.
- `scenario_summary.csv`: one row per capital/policy combination.
- `validation_forecasts.csv`: actual sales proxy, forecast, method and date.
- `protocol_deviations.md`: any changes made after pre-registration.

## 10. Decision and interpretation rule

The hypothesis is supported only if the pre-specified primary comparison moves in the predicted direction under the declared model and assumptions, and the result is not overturned by the pre-specified robustness checks. Report null, mixed and unfavourable results without selective omission.

Even a strong simulated result establishes only that the model behaves in a particular way under the selected historical sales proxy and assumptions. It does not prove that INVENTRA improves real retailer outcomes. External validation with genuine anonymised inventory, order, supplier and cash records is a separate future study.

## 11. Pre-run checklist

- [ ] Obtain the original workbook and record SHA-256.
- [ ] Recompute all cleaning counts from that exact file.
- [ ] Confirm selected SKU and full daily calendar.
- [ ] Freeze train/validation/final-holdout dates.
- [ ] Freeze policy, timing and accounting conventions.
- [ ] Freeze illustrative economic assumptions and sensitivity ranges.
- [ ] Verify paired policies receive identical demand paths.
- [ ] Unit-test lead-time arrivals, cash caps, zero demand, returns exclusion and terminal accounting.
- [ ] Export daily trace and scenario summaries.
- [ ] Have a teacher/research mentor review the design before any journal submission.
