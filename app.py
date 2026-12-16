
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
        if uploaded_file.name.endswith(".csv"):
            df = pd.read_csv(uploaded_file)
        else:
            df = pd.read_excel(uploaded_file)

        st.success("Dataset loaded successfully.")

        st.subheader("Dataset preview")
        st.dataframe(df.head(10), use_container_width=True)

        st.subheader("Configure your data")

        col1, col2, col3 = st.columns(3)

        with col1:
            date_col = st.selectbox(
                "Date column",
                df.columns
            )

        with col2:
            product_col = st.selectbox(
                "Product column",
                df.columns
            )

        with col3:
            quantity_col = st.selectbox(
                "Quantity column",
                df.columns
            )


data = df.copy()

# Explicitly convert dates to a consistent datetime format
data["_parsed_date"] = pd.to_datetime(
    data[date_col],
    errors="coerce",
    utc=True
).dt.tz_convert(None)

# Convert quantities to numeric values
data["_quantity"] = pd.to_numeric(
    data[quantity_col],
    errors="coerce"
)

# Remove invalid observations
data = data.dropna(
    subset=["_parsed_date", "_quantity", product_col]
)

data = data[data["_quantity"] > 0]

products = sorted(
    data[product_col].unique(),
    key=str
)

selected_product = st.selectbox(
    "Select product to analyse",
    products,
    format_func=str
)

product_data = data[
    data[product_col] == selected_product
].copy()

# Aggregate transactions into daily demand
product_data["_date"] = (
    product_data["_parsed_date"].dt.normalize()
)

daily_demand = (
    product_data
    .groupby("_date")["_quantity"]
    .sum()
    .sort_index()
)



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

            chart = px.line(
                daily_demand.reset_index(),
                x="Date",
                y=quantity_col,
                title="Historical Daily Demand"
            )

            st.plotly_chart(
                chart,
                use_container_width=True
            )

            st.subheader("Demand distribution")

            histogram = px.histogram(
                x=daily_demand.values,
                nbins=30,
                title="Distribution of Daily Demand",
                labels={"x": "Daily demand"}
            )

            st.plotly_chart(
                histogram,
                use_container_width=True
            )

            st.subheader("Statistical profile")

            stats = pd.DataFrame({
                "Metric": [
                    "Mean",
                    "Median",
                    "Standard deviation",
                    "Minimum",
                    "Maximum",
                    "25th percentile",
                    "75th percentile"
                ],
                "Value": [
                    daily_demand.mean(),
                    daily_demand.median(),
                    daily_demand.std(),
                    daily_demand.min(),
                    daily_demand.max(),
                    daily_demand.quantile(0.25),
                    daily_demand.quantile(0.75)
                ]
            })

            st.dataframe(stats, hide_index=True)

    except Exception as e:
        st.error(f"Unable to process dataset: {e}")

else:
    st.info("Upload your sales history to begin analysing demand.")
