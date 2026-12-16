# INVENTRA

Inventory intelligence and working-capital optimisation research prototype.

## Current capabilities

- CSV and Excel sales-history upload
- User-selected date, product and quantity columns
- Product-level daily demand aggregation, with zero days inserted only inside the observed date range
- Demand profile and visualisations
- Chronological 80/20 forecasting benchmark: historical average, 7-day moving average and exponential smoothing
- Cash-constrained lost-sales inventory simulation
- Candidate safety-stock comparison across forecasting methods
- Service-level constrained policy selection
- CSV export of policy comparison

## Run locally

```bash
pip install -r requirements.txt
streamlit run app.py
```

## Model assumptions and limitations

The uploaded sales dataset does not reveal true unconstrained demand, stock on hand, supplier lead time, procurement cost, actual stockouts or inventory availability. Those values must be supplied by the user or treated as explicit assumptions.

The simulator models a single product, lost sales, cash-paid procurement, a fixed lead time, per-unit daily holding costs and terminal recovery of remaining on-hand inventory. It does not currently model taxes, returns, variable pricing, supplier capacity, minimum order quantities, credit terms, multiple products or stochastic lead times.

The displayed best-performing policy is selected from a finite candidate grid using the same evaluation period on which its performance is reported. This creates selection bias and makes it a retrospective comparison, not an independent future recommendation. A proper research evaluation should use chronological training, validation for policy selection, and an untouched final holdout for reporting. It is not a proof of global optimality and is not a validated claim of real-world savings.

## Research integrity

INVENTRA is a research prototype. Report assumptions, benchmark methods, data limitations and out-of-sample results. Do not describe simulated stockouts or profits as observed business outcomes.
