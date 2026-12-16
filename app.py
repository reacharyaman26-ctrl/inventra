import streamlit as st
import pandas as pd
import numpy as np
import plotly.express as px

from inventra_engine import evaluate_policies

st.set_page_config(
    page_title="INVENTRA | Inventory Intelligence",
    page_icon="📦",
    layout="wide"
)

st.title("INVENTRA")
st.caption("Inventory Intelligence and Working Capital Optimisation")
st.sidebar.title("INVENTRA")
st.sidebar.caption("Decision support for inventory and liquidity")

st.markdown(
    "Upload transaction-level sales history to explore demand patterns, "
    "compare forecasts and test inventory policies using your own assumptions."
)

uploaded_file = st.file_uploader(
    "Upload sales history",
    type=["csv", "xlsx"],
    help="Expected fields include a transaction date, product identifier and quantity."
)

if uploaded_file is None:
    st.info("Upload a CSV or Excel file to begin.")
    st.markdown(
        "**What INVENTRA does:** demand analytics, forecasting benchmarks, "
        "and a working-capital-constrained inventory policy simulator."
    )
    st.stop()

try:
    if uploaded_file.name.lower().endswith(".csv"):
        raw = pd.read_csv(uploaded_file)
    else:
        raw = pd.read_excel(uploaded_file)

    if raw.empty:
        st.error("The uploaded file contains no rows.")
        st.stop()

    st.success(f"Loaded {len(raw):,} transaction rows.")
    with st.expander("Preview uploaded data"):
        st.dataframe(raw.head(12), use_container_width=True)

    st.subheader("1. Map your data")
    a, b, c = st.columns(3)
    with a:
        date_col = st.selectbox("Date column", raw.columns)
    with b:
        product_col = st.selectbox("Product column", raw.columns)
    with c:
        quantity_col = st.selectbox("Quantity column", raw.columns)

    data = raw.copy()
    data["_date"] = pd.to_datetime(
        data[date_col], errors="coerce", utc=True
    ).dt.tz_convert(None)
    data["_quantity"] = pd.to_numeric(data[quantity_col], errors="coerce")
    data = data.dropna(subset=["_date", "_quantity", product_col])
    data = data[data["_quantity"] > 0]

    if data.empty:
        st.error("No valid rows remain. Check the selected columns and quantity values.")
        st.stop()

    product_values = sorted(data[product_col].unique(), key=str)
    product = st.selectbox(
        "Choose a product",
        product_values,
        format_func=str
    )
    selected = data[data[product_col] == product].copy()
    selected["_day"] = selected["_date"].dt.normalize()
    daily = selected.groupby("_day")["_quantity"].sum().sort_index()

    # Fill only gaps within the observed product-specific date range.
    calendar = pd.date_range(daily.index.min(), daily.index.max(), freq="D")
    daily = daily.reindex(calendar, fill_value=0.0).astype(float)
    daily.index.name = "Date"

    st.divider()
    st.header("2. Demand intelligence")
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Total recorded demand", f"{daily.sum():,.0f}")
    k2.metric("Mean daily demand", f"{daily.mean():,.2f}")
    k3.metric("Daily standard deviation", f"{daily.std():,.2f}")
    k4.metric("Calendar days observed", f"{len(daily):,}")

    demand_frame = daily.rename("Demand").reset_index()
    demand_fig = px.line(
        demand_frame, x="Date", y="Demand",
        title="Daily recorded demand"
    )
    st.plotly_chart(demand_fig, use_container_width=True)

    hist_fig = px.histogram(
        x=daily.values, nbins=35,
        labels={"x": "Units per day"},
        title="Daily demand distribution"
    )
    st.plotly_chart(hist_fig, use_container_width=True)

    profile = pd.DataFrame({
        "Metric": ["Mean", "Median", "Standard deviation", "Minimum",
                   "Maximum", "25th percentile", "75th percentile",
                   "Zero-demand days (%)"],
        "Value": [daily.mean(), daily.median(), daily.std(), daily.min(),
                  daily.max(), daily.quantile(.25), daily.quantile(.75),
                  (daily.eq(0).mean() * 100)]
    })
    with st.expander("Statistical profile"):
        st.dataframe(profile, hide_index=True, use_container_width=True)

    st.divider()
    st.header("3. Forecasting benchmark")
    st.caption(
        "Chronological 80/20 split. These are rolling one-step-ahead "
        "forecasts: each actual test observation becomes available before "
        "the next day's forecast."
    )

    if len(daily) < 25:
        st.warning("At least 25 calendar days are needed for this benchmark.")
    else:
        split = int(len(daily) * .8)
        train = daily.iloc[:split]
        test = daily.iloc[split:]
        history = train.tolist()
        # Warm-start exponential smoothing using the complete training period.
        level = float(train.iloc[0])
        alpha = .2
        for observed in train.iloc[1:]:
            level = alpha * float(observed) + (1 - alpha) * level
        forecast_rows = []

        for date, actual in test.items():
            forecasts = {
                "Historical average": float(train.mean()),
                "7-day moving average": float(np.mean(history[-7:])),
                "Exponential smoothing": level,
            }
            forecast_rows.append({
                "Date": date,
                "Actual": float(actual),
                **forecasts
            })
            value = float(actual)
            history.append(value)
            level = alpha * value + (1 - alpha) * level

        forecast_df = pd.DataFrame(forecast_rows)
        metrics = []
        for method in [
            "Historical average",
            "7-day moving average",
            "Exponential smoothing",
        ]:
            error = forecast_df["Actual"] - forecast_df[method]
            metrics.append({
                "Method": method,
                "MAE": np.mean(np.abs(error)),
                "RMSE": np.sqrt(np.mean(error ** 2)),
                "WAPE (%)": (
                    np.sum(np.abs(error))
                    / max(np.sum(np.abs(forecast_df["Actual"])), 1)
                ) * 100,
            })
        metrics_df = pd.DataFrame(metrics).sort_values("MAE")
        st.dataframe(
            metrics_df.round(2), hide_index=True, use_container_width=True
        )
        st.plotly_chart(
            px.line(
                forecast_df.melt(
                    id_vars="Date", var_name="Series", value_name="Units"
                ),
                x="Date", y="Units", color="Series",
                title="Test-period actual demand and forecasts"
            ),
            use_container_width=True
        )

    st.divider()
    st.header("4. Inventory and working-capital simulator")
    st.warning(
        "The sales file does not contain verified stock on hand, purchase "
        "costs, supplier lead times or actual stockouts. Enter these below. "
        "Simulation outputs are model estimates, not observed business results."
    )

    with st.form("inventory_inputs"):
        x1, x2, x3 = st.columns(3)
        with x1:
            opening_cash = st.number_input(
                "Opening available cash", min_value=0.0, value=1000.0, step=100.0
            )
            opening_inventory = st.number_input(
                "Opening inventory (units)", min_value=0.0, value=300.0, step=10.0
            )
        with x2:
            unit_cost = st.number_input(
                "Purchase cost per unit", min_value=0.01, value=1.0, step=0.1
            )
            selling_price = st.number_input(
                "Selling price per unit", min_value=0.0, value=1.79, step=0.1
            )
        with x3:
            holding_cost = st.number_input(
                "Holding cost per unit per day", min_value=0.0, value=0.05, step=0.01
            )
            lead_time = st.number_input(
                "Supplier lead time (days)", min_value=0, value=3, step=1
            )

        y1, y2, y3 = st.columns(3)
        with y1:
            service_target = st.slider(
                "Target fill rate (%)", min_value=50, max_value=99, value=80
            )
        with y2:
            recovery = st.slider(
                "Terminal inventory recovery (%)",
                min_value=0, max_value=100, value=75
            )
        with y3:
            max_buffer = st.select_slider(
                "Maximum safety-stock tested",
                options=[200, 400, 600, 800, 1000, 1500, 2000],
                value=1000
            )

        run = st.form_submit_button(
            "Run inventory policy analysis",
            type="primary",
            use_container_width=True
        )

    if run:
        if len(daily) < 25:
            st.error("Not enough daily observations to run a train/test simulation.")
        else:
            split = int(len(daily) * .8)
            train_values = daily.iloc[:split].to_numpy()
            test_values = daily.iloc[split:].to_numpy()

            with st.spinner("Evaluating candidate inventory policies..."):
                table, recommendation = evaluate_policies(
                    train_values,
                    test_values,
                    opening_cash=opening_cash,
                    opening_inventory=opening_inventory,
                    unit_cost=unit_cost,
                    selling_price=selling_price,
                    daily_holding_cost=holding_cost,
                    lead_time=int(lead_time),
                    service_target=float(service_target),
                    inventory_recovery=float(recovery) / 100,
                    safety_stock_grid=range(0, int(max_buffer) + 1, 50),
                )

            chosen = recommendation["selected"]
            st.subheader("Best-performing tested policy")
            st.info(recommendation["status"])
            st.warning(
                "Research caveat: the policy is selected using performance on "
                "the displayed evaluation period. This makes it a retrospective "
                "best among the tested candidates, not an independently validated "
                "future recommendation. Use a separate validation period and "
                "untouched final holdout before claiming predictive performance."
            )

            m1, m2, m3, m4 = st.columns(4)
            m1.metric("Forecast method", chosen["method"])
            m2.metric("Safety stock", f'{chosen["safety_stock"]:,.0f} units')
            m3.metric("Simulated fill rate", f'{chosen["fill_rate"]:.2f}%')
            m4.metric("Modelled terminal wealth", f'{chosen["terminal_wealth"]:,.2f}')

            detail = pd.DataFrame({
                "Metric": [
                    "Ending cash",
                    "Ending inventory",
                    "Total test demand",
                    "Units sold",
                    "Unfilled demand (modelled)",
                    "Procurement expenditure",
                    "Holding costs",
                    "Sales revenue",
                    "Days constrained by available cash",
                ],
                "Value": [
                    chosen["ending_cash"],
                    chosen["ending_inventory"],
                    chosen["total_demand"],
                    chosen["units_sold"],
                    chosen["stockout_units"],
                    chosen["procurement_cost"],
                    chosen["holding_cost"],
                    chosen["revenue"],
                    chosen["cash_constraint_days"],
                ],
            })
            st.dataframe(detail, hide_index=True, use_container_width=True)

            st.subheader("Candidate policy comparison")
            display = table[[
                "method", "safety_stock", "terminal_wealth", "fill_rate",
                "stockout_units", "ending_inventory", "ending_cash",
                "procurement_cost", "holding_cost", "cash_constraint_days"
            ]].rename(columns={
                "method": "Forecast method",
                "safety_stock": "Safety stock",
                "terminal_wealth": "Terminal wealth",
                "fill_rate": "Fill rate (%)",
                "stockout_units": "Unfilled demand",
                "ending_inventory": "Ending inventory",
                "ending_cash": "Ending cash",
                "procurement_cost": "Procurement cost",
                "holding_cost": "Holding cost",
                "cash_constraint_days": "Cash-constrained days",
            })
            st.dataframe(
                display.round(2), hide_index=True, use_container_width=True
            )

            st.plotly_chart(
                px.scatter(
                    table,
                    x="fill_rate",
                    y="terminal_wealth",
                    color="method",
                    size="safety_stock",
                    hover_data=["safety_stock", "stockout_units"],
                    title="Service level versus modelled terminal wealth",
                    labels={
                        "fill_rate": "Fill rate (%)",
                        "terminal_wealth": "Terminal wealth",
                        "method": "Forecast method",
                    }
                ),
                use_container_width=True
            )

            st.download_button(
                "Download policy comparison (CSV)",
                data=table.to_csv(index=False).encode("utf-8"),
                file_name="inventra_policy_comparison.csv",
                mime="text/csv",
                use_container_width=True
            )

    st.divider()
    st.caption(
        "INVENTRA research prototype. Historical sales are not equivalent "
        "to unconstrained customer demand: stockouts, returns, availability, "
        "promotions and bulk transactions may affect the observed series. "
        "The simulator uses explicit assumptions and should be validated "
        "against real operational data before business use."
    )

except Exception as exc:
    st.error(f"INVENTRA could not process this file: {exc}")
    st.exception(exc)
