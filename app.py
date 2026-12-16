import streamlit as st
import pandas as pd
import numpy as np
import plotly.express as px

st.set_page_config(
    page_title="INVENTRA",
    page_icon="📦",
    layout="wide"
)

st.title("INVENTRA")
st.caption("Inventory Intelligence and Working Capital Optimisation")

st.sidebar.title("INVENTRA")
st.sidebar.write("Demand Analytics")

st.header("Upload your sales data")

uploaded_file = st.file_uploader(
    "Upload CSV or Excel",
    type=["csv", "xlsx"]
)

if uploaded_file is not None:
    try:
        if uploaded_file.name.lower().endswith(".csv"):
            df = pd.read_csv(uploaded_file)
        else:
            df = pd.read_excel(uploaded_file)

        if df.empty:
            st.error("The uploaded dataset is empty.")
            st.stop()

        st.success("Dataset loaded successfully.")
        st.subheader("Dataset preview")
        st.dataframe(df.head(10), use_container_width=True)

        st.subheader("Configure your data")
        col1, col2, col3 = st.columns(3)

        with col1:
            date_col = st.selectbox("Date column", df.columns)
        with col2:
            product_col = st.selectbox("Product column", df.columns)
        with col3:
            quantity_col = st.selectbox("Quantity column", df.columns)

        data = df.copy()
        data["_parsed_date"] = pd.to_datetime(
            data[date_col], errors="coerce", utc=True
        ).dt.tz_convert(None)
        data["_quantity"] = pd.to_numeric(
            data[quantity_col], errors="coerce"
        )

        data = data.dropna(
            subset=["_parsed_date", "_quantity", product_col]
        )
        data = data[data["_quantity"] > 0]

        if data.empty:
            st.warning("No valid positive-quantity observations were found.")
            st.stop()

        products = sorted(data[product_col].unique(), key=str)
        selected_product = st.selectbox(
            "Select product to analyse", products, format_func=str
        )

        product_data = data[data[product_col] == selected_product].copy()
        product_data["_date"] = product_data["_parsed_date"].dt.normalize()

        daily_demand = (
            product_data.groupby("_date")["_quantity"].sum().sort_index()
        )

        # Add zero-demand days between the first and last recorded sale.
        full_dates = pd.date_range(
            daily_demand.index.min(), daily_demand.index.max(), freq="D"
        )
        daily_demand = daily_demand.reindex(full_dates, fill_value=0.0)
        daily_demand.index.name = "Date"

        if len(daily_demand) == 0:
            st.warning("No valid demand observations found.")
        else:
            st.divider()
            st.header("Demand Intelligence")

            mean_demand = daily_demand.mean()
            std_demand = daily_demand.std()
            total_demand = daily_demand.sum()

            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Total demand", f"{total_demand:,.0f}")
            c2.metric("Average daily demand", f"{mean_demand:,.2f}")
            c3.metric("Demand volatility", f"{std_demand:,.2f}")
            c4.metric("Observation days", f"{len(daily_demand):,}")

            st.subheader("Daily demand")
            chart_data = daily_demand.rename("Daily demand").reset_index()
            chart = px.line(
                chart_data,
                x="Date",
                y="Daily demand",
                title="Historical Daily Demand"
            )
            st.plotly_chart(chart, use_container_width=True)

            st.subheader("Demand distribution")
            histogram = px.histogram(
                x=daily_demand.values,
                nbins=30,
                title="Distribution of Daily Demand",
                labels={"x": "Daily demand"}
            )
            st.plotly_chart(histogram, use_container_width=True)

            st.subheader("Statistical profile")
            stats = pd.DataFrame({
                "Metric": [
                    "Mean", "Median", "Standard deviation", "Minimum",
                    "Maximum", "25th percentile", "75th percentile"
                ],
                "Value": [
                    daily_demand.mean(), daily_demand.median(),
                    daily_demand.std(), daily_demand.min(),
                    daily_demand.max(), daily_demand.quantile(0.25),
                    daily_demand.quantile(0.75)
                ]
            })
            st.dataframe(stats, hide_index=True)

            st.divider()
            st.header("Demand Forecasting Engine")
            st.write(
                "Compare three forecasting methods using a chronological "
                "80/20 training and test split."
            )

            demand = daily_demand.astype(float)

            if len(demand) < 20:
                st.warning(
                    "At least 20 daily observations are needed for forecasting."
                )
            else:
                split = int(len(demand) * 0.8)
                train = demand.iloc[:split]
                test = demand.iloc[split:]

                predictions = {
                    "Historical Average": [],
                    "Moving Average (7-day)": [],
                    "Exponential Smoothing": []
                }

                actual_history = train.tolist()
                alpha = 0.2
                smoothing_level = float(train.iloc[0])

                for actual in test:
                    predictions["Historical Average"].append(
                        float(train.mean())
                    )
                    predictions["Moving Average (7-day)"].append(
                        float(np.mean(actual_history[-7:]))
                    )
                    predictions["Exponential Smoothing"].append(
                        smoothing_level
                    )

                    actual_value = float(actual)
                    actual_history.append(actual_value)
                    smoothing_level = (
                        alpha * actual_value
                        + (1 - alpha) * smoothing_level
                    )

                results = []
                for method, values in predictions.items():
                    predicted = np.asarray(values, dtype=float)
                    actual_values = test.to_numpy(dtype=float)
                    errors = actual_values - predicted

                    mae = np.mean(np.abs(errors))
                    rmse = np.sqrt(np.mean(errors ** 2))
                    wape = (
                        np.sum(np.abs(errors))
                        / max(np.sum(np.abs(actual_values)), 1)
                    ) * 100

                    results.append({
                        "Method": method,
                        "MAE": round(float(mae), 2),
                        "RMSE": round(float(rmse), 2),
                        "WAPE (%)": round(float(wape), 2)
                    })

                results_df = pd.DataFrame(results).sort_values("MAE")
                st.subheader("Forecast accuracy comparison")
                st.dataframe(
                    results_df,
                    use_container_width=True,
                    hide_index=True
                )

                best_method = results_df.iloc[0]["Method"]
                st.success(f"Lowest test MAE: {best_method}")

                st.subheader("Actual vs predicted demand")
                forecast_chart = pd.DataFrame({
                    "Date": test.index,
                    "Actual demand": test.to_numpy(),
                    **predictions
                }).melt(
                    id_vars="Date",
                    var_name="Series",
                    value_name="Demand"
                )

                fig = px.line(
                    forecast_chart,
                    x="Date",
                    y="Demand",
                    color="Series",
                    title="Out-of-sample forecasting performance"
                )
                st.plotly_chart(fig, use_container_width=True)

                st.caption(
                    "Evaluation note: forecasts are one-step-ahead. "
                    "Actual test observations update the forecasts for "
                    "subsequent days. The test period is not used to fit "
                    "the historical-average benchmark."
                )

    except Exception as e:
        st.error(f"Unable to process dataset: {e}")

else:
    st.info("Upload your sales history to begin analysing demand.")
