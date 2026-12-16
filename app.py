import streamlit as st
import pandas as pd
import numpy as np
import plotly.express as px
import plotly.graph_objects as go

from inventra_engine import evaluate_policies, simulate_policy
from advanced_models import (FORECAST_METHODS, rolling_origin_backtest, detect_demand_shifts, bayesian_poisson_reorder_point, value_of_information_gamma_poisson)

st.set_page_config(
    page_title="INVENTRA | Operations Intelligence",
    page_icon="◈",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ---------- Visual system ----------
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Mono:wght@400;500&family=DM+Sans:wght@400;500;600;700;800&display=swap');
:root { --ink:#17251f; --muted:#748078; --paper:#f5f7f4; --line:#e4eae4; --green:#176b50; --lime:#c7f36b; }
html, body, [class*="css"] { font-family:'DM Sans',sans-serif; }
.stApp { background:var(--paper); color:var(--ink); }
.block-container { padding-top:2rem; padding-bottom:3rem; max-width:1440px; }
[data-testid="stSidebar"] { background:#14251f; border-right:1px solid #263b32; }
[data-testid="stSidebar"] * { color:#edf4ee !important; }
[data-testid="stSidebar"] [data-testid="stFileUploader"] section { background:#20372e; border:1px dashed #547363; }
[data-testid="stSidebar"] .stRadio label { padding:9px 12px; border-radius:9px; }
[data-testid="stSidebar"] .stRadio label:hover { background:#243b31; }
.brand { font-size:25px; font-weight:800; letter-spacing:-1.2px; color:#f5fbf5; }
.brand span { color:#c7f36b; }
.brand-sub { color:#9bb2a4; font-size:10px; letter-spacing:2.1px; text-transform:uppercase; margin-top:2px; }
.side-note { color:#9bb2a4; font-size:11px; line-height:1.6; }
.eyebrow { color:#287354; font-family:'DM Mono',monospace; font-size:11px; letter-spacing:1.6px; text-transform:uppercase; }
.hero { background:#173d30; color:#f5fbf5; border-radius:18px; padding:30px 34px; margin:4px 0 24px 0; position:relative; overflow:hidden; }
.hero:after { content:'◈'; position:absolute; right:36px; top:-40px; font-size:190px; color:rgba(199,243,107,.08); }
.hero h1 { color:#f5fbf5; font-size:36px; line-height:1.12; letter-spacing:-1.5px; margin:8px 0 10px 0; }
.hero p { color:#c0d3c7; max-width:650px; font-size:14px; margin:0; }
.hero .eyebrow { color:#c7f36b; }
.metric-card { background:white; border:1px solid var(--line); border-radius:14px; padding:17px 19px; min-height:108px; }
.metric-label { color:#78857d; font-size:11px; text-transform:uppercase; letter-spacing:1px; }
.metric-value { color:#1b3328; font-size:27px; font-weight:800; letter-spacing:-1px; margin-top:8px; }
.metric-foot { color:#87938b; font-size:11px; margin-top:2px; }
.section-head { font-size:20px; font-weight:800; letter-spacing:-.5px; color:#1b3026; margin:20px 0 4px 0; }
.section-sub { color:#7a877f; font-size:12px; margin-bottom:14px; }
.panel { background:white; border:1px solid var(--line); border-radius:14px; padding:18px 20px; }
.status-pill { display:inline-block; background:#e9f5ed; color:#176b50; border-radius:20px; padding:5px 10px; font-size:10px; font-weight:700; letter-spacing:.7px; }
div[data-testid="stMetric"] { background:white; border:1px solid var(--line); padding:15px 17px; border-radius:13px; }
div[data-testid="stMetricLabel"] { color:#78857d; font-size:11px; text-transform:uppercase; letter-spacing:.7px; }
div[data-testid="stMetricValue"] { color:#1b3328; font-weight:800; }
.stButton>button, .stFormSubmitButton>button { border-radius:9px; font-weight:700; min-height:42px; }
.stButton>button[kind="primary"], .stFormSubmitButton>button[kind="primary"] { background:#176b50; border:1px solid #176b50; }
[data-testid="stDataFrame"] { border:1px solid var(--line); border-radius:10px; }
hr { border-color:var(--line); }
footer { visibility:hidden; }
</style>
""", unsafe_allow_html=True)

# ---------- Sidebar ----------
with st.sidebar:
    st.markdown('<div class="brand">INVENT<span>RA</span></div><div class="brand-sub">Operations intelligence</div>', unsafe_allow_html=True)
    st.markdown("---")
    page = st.radio(
        "WORKSPACE",
        ["Overview", "Demand analytics", "Forecast lab", "Inventory optimiser", "Capital intelligence", "Experiment studio", "Research export"],
        label_visibility="visible",
    )
    st.markdown("---")
    st.markdown("**DATA SOURCE**")
    uploaded_file = st.file_uploader("Import sales history", type=["csv", "xlsx"])
    st.markdown('<div class="side-note">CSV or Excel · Transaction-level or daily sales<br>Supported formats: .csv, .xlsx</div>', unsafe_allow_html=True)
    st.markdown("---")
    st.markdown('<div class="side-note">INVENTRA RESEARCH EDITION<br>Decision support under demand uncertainty</div>', unsafe_allow_html=True)

# ---------- Load and map data ----------
raw = None
daily = None
product = None
if uploaded_file is not None:
    try:
        if uploaded_file.name.lower().endswith(".csv"):
            raw = pd.read_csv(uploaded_file)
        else:
            raw = pd.read_excel(uploaded_file)
        if raw.empty:
            st.error("The uploaded file contains no rows.")
            st.stop()
        with st.sidebar:
            st.markdown("**MAP YOUR COLUMNS**")
            date_col = st.selectbox("Date field", raw.columns, key="map_date")
            product_col = st.selectbox("Product field", raw.columns, key="map_product")
            quantity_col = st.selectbox("Quantity field", raw.columns, key="map_quantity")
        data = raw.copy()
        data["_date"] = pd.to_datetime(data[date_col], errors="coerce", utc=True).dt.tz_convert(None)
        data["_quantity"] = pd.to_numeric(data[quantity_col], errors="coerce")
        data = data.dropna(subset=["_date", "_quantity", product_col])
        data = data[data["_quantity"] > 0]
        if data.empty:
            st.error("No valid positive-quantity sales rows found. Check your column mapping.")
            st.stop()
        choices = sorted(data[product_col].unique(), key=str)
        with st.sidebar:
            product = st.selectbox("PRODUCT", choices, format_func=str)
        selected = data[data[product_col] == product].copy()
        selected["_day"] = selected["_date"].dt.normalize()
        daily = selected.groupby("_day")["_quantity"].sum().sort_index()
        calendar = pd.date_range(daily.index.min(), daily.index.max(), freq="D")
        daily = daily.reindex(calendar, fill_value=0.0).astype(float)
        daily.index.name = "Date"
    except Exception as exc:
        st.error(f"Unable to read this dataset: {exc}")
        st.stop()

# ---------- Shared helpers ----------
def section(title, subtitle=None):
    st.markdown(f'<div class="section-head">{title}</div>', unsafe_allow_html=True)
    if subtitle:
        st.markdown(f'<div class="section-sub">{subtitle}</div>', unsafe_allow_html=True)

def metric_card(label, value, foot=""):
    st.markdown(
        f'<div class="metric-card"><div class="metric-label">{label}</div>'
        f'<div class="metric-value">{value}</div><div class="metric-foot">{foot}</div></div>',
        unsafe_allow_html=True,
    )

def chart_theme(fig, height=320):
    fig.update_layout(
        height=height, paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="DM Sans", color="#536158", size=11),
        margin=dict(l=8,r=8,t=42,b=8),
        legend=dict(orientation="h", y=1.12, x=0),
        xaxis=dict(showgrid=False, linecolor="#e4eae4"),
        yaxis=dict(showgrid=True, gridcolor="#edf1ed", zeroline=False),
    )
    return fig

def forecast_data(series, initial_window=None):
    if initial_window is None:
        initial_window = max(20, int(len(series) * .6))
    metrics, predictions = rolling_origin_backtest(
        series.to_numpy(), initial_window=int(initial_window), step=1
    )
    return metrics, predictions, int(initial_window)

# ---------- Page shell ----------
st.markdown(
    f'<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px">'
    f'<div><div class="eyebrow">INVENTORY & WORKING CAPITAL PLATFORM</div>'
    f'<div style="font-size:12px;color:#7b887f;margin-top:3px">{page.upper()}</div></div>'
    f'<div class="status-pill">● RESEARCH EDITION</div></div>',
    unsafe_allow_html=True,
)

if page == "Overview":
    st.markdown("""
    <div class="hero">
      <div class="eyebrow">A clearer view of inventory decisions</div>
      <h1>Turn demand signals<br>into smarter decisions.</h1>
      <p>Explore sales patterns, compare demand forecasts and test procurement strategies against working-capital constraints.</p>
    </div>
    """, unsafe_allow_html=True)
    if daily is None:
        section("Your workspace is ready", "Import a sales file from the sidebar to populate your operating dashboard.")
        a,b,c = st.columns(3)
        with a: metric_card("01 · DEMAND","Analyse","Understand daily demand and volatility")
        with b: metric_card("02 · FORECAST","Compare","Benchmark simple forecasting methods")
        with c: metric_card("03 · CAPITAL","Optimise","Simulate inventory policies under cash limits")
        st.markdown("<br>", unsafe_allow_html=True)
        st.info("Start by importing a CSV or Excel sales history using the left-hand panel.")
    else:
        section("Portfolio snapshot", f"Selected product: {product}")
        a,b,c,d = st.columns(4)
        with a: metric_card("TOTAL UNITS",f"{daily.sum():,.0f}", "Recorded positive sales")
        with b: metric_card("DAILY AVERAGE",f"{daily.mean():,.1f}", "Units per calendar day")
        with c: metric_card("VOLATILITY",f"{daily.std():,.1f}", "Standard deviation")
        with d: metric_card("ZERO-DEMAND DAYS",f"{daily.eq(0).mean()*100:.1f}%", "Within observed date range")
        section("Demand over time", "Daily aggregated sales, with zero-sales days inserted only between first and last transaction.")
        fig=px.area(daily.rename("Units").reset_index(),x="Date",y="Units")
        fig.update_traces(line_color="#176b50",fillcolor="rgba(23,107,80,.12)")
        st.plotly_chart(chart_theme(fig,340),use_container_width=True)
        section("Quick navigation","Choose a workspace to explore the dataset in more depth.")
        a,b,c=st.columns(3)
        with a:
            st.markdown('<div class="panel"><b>Demand analytics</b><p style="color:#7a877f;font-size:12px">Distribution, seasonality and demand concentration.</p></div>',unsafe_allow_html=True)
        with b:
            st.markdown('<div class="panel"><b>Forecast lab</b><p style="color:#7a877f;font-size:12px">Chronological holdout benchmarks and error metrics.</p></div>',unsafe_allow_html=True)
        with c:
            st.markdown('<div class="panel"><b>Inventory optimiser</b><p style="color:#7a877f;font-size:12px">Test procurement policies under explicit assumptions.</p></div>',unsafe_allow_html=True)

elif page == "Demand analytics":
    st.markdown('<div class="hero"><div class="eyebrow">01 / Understand the signal</div><h1>Demand analytics</h1><p>Inspect demand levels, variation and the shape of the sales distribution before making inventory decisions.</p></div>',unsafe_allow_html=True)
    if daily is None:
        st.info("Import a sales file in the sidebar to begin.")
    else:
        a,b,c,d=st.columns(4)
        with a: metric_card("TOTAL DEMAND",f"{daily.sum():,.0f}")
        with b: metric_card("MEAN",f"{daily.mean():,.2f}","Units / day")
        with c: metric_card("MEDIAN",f"{daily.median():,.2f}","Units / day")
        with d: metric_card("STD. DEVIATION",f"{daily.std():,.2f}")
        section("Demand timeline","Daily sales aggregated by date.")
        fig=px.line(daily.rename("Units").reset_index(),x="Date",y="Units")
        fig.update_traces(line_color="#176b50",line_width=2)
        st.plotly_chart(chart_theme(fig,360),use_container_width=True)
        left,right=st.columns(2)
        with left:
            section("Distribution","How frequently different daily demand levels occur.")
            hist=px.histogram(x=daily.values,nbins=35)
            hist.update_traces(marker_color="#3d9470")
            hist.update_layout(xaxis_title="Units per day",yaxis_title="Days")
            st.plotly_chart(chart_theme(hist,300),use_container_width=True)
        with right:
            section("Demand by weekday","Average demand for each weekday.")
            weekday=daily.groupby(daily.index.day_name()).mean().reindex(["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"])
            wf=px.bar(x=weekday.index,y=weekday.values)
            wf.update_traces(marker_color="#176b50")
            wf.update_layout(xaxis_title="",yaxis_title="Average units")
            st.plotly_chart(chart_theme(wf,300),use_container_width=True)
        section("Statistical profile")
        profile=pd.DataFrame({"Metric":["Minimum","25th percentile","Median","75th percentile","90th percentile","95th percentile","Maximum","Zero-demand days (%)"],"Value":[daily.min(),daily.quantile(.25),daily.median(),daily.quantile(.75),daily.quantile(.9),daily.quantile(.95),daily.max(),daily.eq(0).mean()*100]})
        st.dataframe(profile.round(2),hide_index=True,use_container_width=True)

elif page == "Forecast lab":
    st.markdown('<div class="hero"><div class="eyebrow">02 / Test the signal</div><h1>Forecast lab</h1><p>Compare classical, trend and intermittent-demand models using expanding-window rolling-origin backtesting.</p></div>',unsafe_allow_html=True)
    if daily is None:
        st.info("Import a sales file in the sidebar to begin.")
    elif len(daily)<25:
        st.warning("At least 25 calendar observations are required for rolling-origin evaluation.")
    else:
        default_window=max(20,int(len(daily)*.6))
        initial_window=st.slider("Initial training window (days)",20,len(daily)-5,min(default_window,len(daily)-5),step=1)
        with st.spinner("Running expanding-window backtests across six forecasting models..."):
            metrics,predictions,window=forecast_data(daily,initial_window)
        best=metrics.iloc[0]
        a,b,c,d=st.columns(4)
        with a: metric_card("ROLLING ORIGINS",f"{predictions['Origin'].nunique():,}")
        with b: metric_card("MODELS TESTED",f"{len(metrics)}")
        with c: metric_card("LOWEST MAE",f"{best['MAE']:,.2f}")
        with d: metric_card("BEST MODEL",best["Method"])
        section("Model leaderboard","Expanding-window one-step-ahead forecasts. Every forecast uses only observations available before its origin.")
        st.dataframe(metrics.round(3),hide_index=True,use_container_width=True)
        selected_method=st.selectbox("Inspect forecast path",FORECAST_METHODS,index=FORECAST_METHODS.index(best["Method"]))
        chosen=predictions[predictions["Method"]==selected_method].copy()
        chosen["Date"]=daily.index[chosen["Origin"].astype(int)]
        chart_df=chosen[["Date","Actual","Forecast"]].melt(id_vars="Date",var_name="Series",value_name="Units")
        fig=px.line(chart_df,x="Date",y="Units",color="Series",color_discrete_map={"Actual":"#17251f","Forecast":"#27956c"})
        st.plotly_chart(chart_theme(fig,390),use_container_width=True)
        with st.expander("Inspect all rolling-origin predictions"):
            st.dataframe(predictions.round(2),hide_index=True,use_container_width=True)
            st.download_button("Download rolling-origin predictions",predictions.to_csv(index=False).encode("utf-8"),"inventra_rolling_origin_predictions.csv")
        st.caption("Croston SBA and TSB are designed for intermittent demand. Holt linear trend extrapolates a smoothed level and trend. No single model is assumed to be best; compare out-of-sample errors for this dataset.")

elif page == "Inventory optimiser":
    st.markdown('<div class="hero"><div class="eyebrow">03 / Decide with constraints</div><h1>Inventory optimiser</h1><p>Compare candidate replenishment policies under cash, lead-time and service-level assumptions.</p></div>',unsafe_allow_html=True)
    if daily is None:
        st.info("Import a sales file in the sidebar to begin.")
    elif len(daily)<25:
        st.warning("At least 25 calendar observations are required for the current simulation.")
    else:
        st.markdown('<div class="panel"><b>Model assumptions</b><p style="color:#7a877f;font-size:12px">The sales file does not contain verified stock on hand, supplier lead times, procurement costs or actual stockouts. Enter assumptions below. Results are simulations, not observed business outcomes.</p></div>',unsafe_allow_html=True)
        with st.form("optimiser_inputs"):
            x1,x2,x3=st.columns(3)
            with x1:
                cash=st.number_input("Available opening cash",min_value=0.0,value=1000.0,step=100.0)
                stock=st.number_input("Opening inventory (units)",min_value=0.0,value=300.0,step=10.0)
            with x2:
                cost=st.number_input("Purchase cost / unit",min_value=.01,value=1.0,step=.1)
                price=st.number_input("Selling price / unit",min_value=0.0,value=1.79,step=.1)
            with x3:
                holding=st.number_input("Holding cost / unit / day",min_value=0.0,value=.05,step=.01)
                lead=int(st.number_input("Supplier lead time (days)",min_value=0,value=3,step=1))
            q1,q2=st.columns(2)
            with q1:
                service=st.slider("Target fill rate",50,99,80)
            with q2:
                recovery=st.slider("Terminal inventory recovery",0,100,75)
            max_buffer=st.select_slider("Maximum safety stock to test",[200,400,600,800,1000,1500,2000],value=1000)
            submit=st.form_submit_button("Run policy analysis",type="primary",use_container_width=True)
        if submit:
            # Three-way chronological design:
            # 60% policy development, 20% policy selection, 20% untouched final evaluation.
            validation_end = int(len(daily) * 0.8)
            development_end = int(len(daily) * 0.6)
            development = daily.iloc[:development_end].to_numpy()
            validation = daily.iloc[development_end:validation_end].to_numpy()
            final_history = daily.iloc[:validation_end].to_numpy()
            final_holdout = daily.iloc[validation_end:].to_numpy()

            if len(development) < 10 or len(validation) < 5 or len(final_holdout) < 5:
                st.error("Not enough observations for the three-way chronological evaluation.")
            else:
                with st.spinner("Selecting a policy on validation data, then testing it on unseen data..."):
                    validation_table, recommendation = evaluate_policies(
                        development, validation,
                        opening_cash=cash, opening_inventory=stock, unit_cost=cost,
                        selling_price=price, daily_holding_cost=holding, lead_time=lead,
                        service_target=float(service), inventory_recovery=recovery/100,
                        safety_stock_grid=range(0,int(max_buffer)+1,50),
                    )
                    selected_policy = recommendation["selected"]
                    final_result = simulate_policy(
                        final_history, final_holdout,
                        method=selected_policy["method"],
                        safety_stock=selected_policy["safety_stock"],
                        opening_cash=cash, opening_inventory=stock, unit_cost=cost,
                        selling_price=price, daily_holding_cost=holding, lead_time=lead,
                        inventory_recovery=recovery/100,
                    )

                st.success("Policy selection completed on the validation period. The final holdout was not used to choose the policy.")
                st.caption(
                    f"Development: {daily.index[0].date()} to {daily.index[development_end-1].date()} · "
                    f"Validation: {daily.index[development_end].date()} to {daily.index[validation_end-1].date()} · "
                    f"Untouched final holdout: {daily.index[validation_end].date()} to {daily.index[-1].date()}"
                )
                if not recommendation["service_feasible"]:
                    st.warning(
                        "No candidate met the target fill rate on validation data. "
                        "The highest-fill candidate was carried forward unchanged to the final holdout."
                    )
                else:
                    st.info("At least one candidate met the service target on validation data.")

                section("Policy selected using validation data")
                a,b,c=st.columns(3)
                with a: metric_card("SELECTED METHOD",selected_policy["method"])
                with b: metric_card("SAFETY STOCK",f'{selected_policy["safety_stock"]:,.0f}')
                with c: metric_card("VALIDATION FILL RATE",f'{selected_policy["fill_rate"]:.2f}%')

                section("Final holdout performance","These results come from the final 20% of the timeline, which was not used for policy selection.")
                a,b,c,d=st.columns(4)
                with a: metric_card("FINAL FILL RATE",f"{final_result.fill_rate:.2f}%")
                with b: metric_card("TERMINAL WEALTH",f"{final_result.terminal_wealth:,.2f}")
                with c: metric_card("UNFILLED DEMAND",f"{final_result.stockout_units:,.0f}")
                with d: metric_card("ENDING CASH",f"{final_result.ending_cash:,.2f}")

                details=pd.DataFrame({
                    "Metric":["Ending cash","Ending inventory","Total test demand","Units sold","Unfilled demand (modelled)","Procurement expenditure","Holding costs","Sales revenue","Cash-constrained days"],
                    "Value":[final_result.ending_cash,final_result.ending_inventory,final_result.total_demand,final_result.units_sold,final_result.stockout_units,final_result.procurement_cost,final_result.holding_cost,final_result.revenue,final_result.cash_constraint_days]
                })
                st.dataframe(details.round(2),hide_index=True,use_container_width=True)

                section("Validation policy frontier","Candidate policies are compared on validation data only. The selected policy is then frozen before final testing.")
                fig=px.scatter(validation_table,x="fill_rate",y="terminal_wealth",color="method",size="safety_stock",hover_data=["safety_stock","stockout_units"],labels={"fill_rate":"Validation fill rate (%)","terminal_wealth":"Validation terminal wealth","method":"Forecast"})
                st.plotly_chart(chart_theme(fig,370),use_container_width=True)

                section("All validation candidates")
                st.dataframe(validation_table.round(2),hide_index=True,use_container_width=True)
                st.download_button("Export validation policy comparison",validation_table.to_csv(index=False).encode("utf-8"),"inventra_validation_policy_comparison.csv","text/csv",use_container_width=True)
                st.caption("Important: the final holdout is evaluated once for this run. Repeatedly changing assumptions after viewing holdout results can turn it into another validation set. For a formal study, preserve a final untouched dataset or use rolling-origin evaluation.")
st.markdown('<div style="margin-top:42px;padding-top:14px;border-top:1px solid #e4eae4;color:#8a968e;font-size:10px;letter-spacing:.5px">INVENTRA · RESEARCH PROTOTYPE · MODEL OUTPUTS DEPEND ON USER-SUPPLIED ASSUMPTIONS</div>',unsafe_allow_html=True)
