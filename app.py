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
        with st.spinner("Running expanding-window backtests across all available forecasting methods..."):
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

elif page == "Capital intelligence":
    st.markdown('<div class="hero"><div class="eyebrow">04 / Connect inventory to finance</div><h1>Capital intelligence</h1><p>Translate probabilistic demand into a reorder point, affordable purchase plan and value-of-information decision.</p></div>',unsafe_allow_html=True)
    if daily is None:
        st.info("Import a sales file in the sidebar to begin.")
    elif not np.allclose(daily.to_numpy(),np.round(daily.to_numpy())):
        st.warning("The Bayesian Gamma-Poisson modules require integer daily demand counts. This product contains fractional quantities, so this module is disabled for this series.")
    else:
        st.markdown("#### Bayesian demand and replenishment")
        a,b,c=st.columns(3)
        with a: cash=st.number_input("Available cash",min_value=0.0,value=1000.0,step=100.0,key="cap_cash")
        with b: inventory=st.number_input("On-hand inventory",min_value=0,value=50,step=5,key="cap_inv")
        with c: unit_cost=st.number_input("Procurement cost per unit",min_value=.01,value=1.0,step=.1,key="cap_cost")
        d,e,fcol=st.columns(3)
        with d: lead=st.number_input("Supplier lead time (days)",min_value=0,max_value=90,value=3,key="cap_lead")
        with e: service=st.slider("Target cycle service level (%)",50,99,90,key="cap_service")
        with fcol: prior_strength=st.number_input("Gamma prior strength",min_value=.1,value=2.0,step=.5,key="cap_prior")
        mean_daily=float(daily.mean())
        prior_rate=prior_strength/max(mean_daily,1e-6)
        posterior=bayesian_poisson_reorder_point(daily.to_numpy(),lead_protection_days=int(lead)+1,service_level=service/100,prior_shape=prior_strength,prior_rate=prior_rate)
        reorder=int(posterior["reorder_point"])
        gap=max(0,reorder-int(inventory))
        affordable=int(np.floor(cash/unit_cost))
        order=min(gap,affordable)
        a,b,c=st.columns(3)
        with a: metric_card("BAYESIAN REORDER POINT",f"{reorder:,}","Predictive quantile over lead time + review day")
        with b: metric_card("AFFORDABLE ORDER",f"{order:,}","Units affordable from available cash")
        with c: metric_card("CAPITAL SHORTFALL",f"{max(0,gap-affordable)*unit_cost:,.2f}","Cash needed to reach reorder point")
        st.markdown(f"Posterior mean demand: **{posterior['posterior_mean_daily']:.2f} units/day** · Predictive mean over protection period: **{posterior['predictive_mean']:.1f}** · Predictive SD: **{posterior['predictive_sd']:.1f}**")
        st.caption("Assumption: conditionally iid Poisson daily demand with an unknown constant rate and a Gamma prior. It does not capture serial dependence or structural demand shifts. Treat this as a benchmark, not a universal reorder rule.")
        st.markdown("---")
        st.markdown("#### Endogenous information acquisition")
        st.write("Should the firm pay to obtain an additional demand sample before choosing its order? This experiment compares a prior-only newsvendor decision with a Bayesian posterior decision after a hypothetical sample.")
        x1,x2,x3=st.columns(3)
        with x1: sample_days=st.slider("Information sample length (days)",1,30,7)
        with x2: protection_days=st.slider("Decision protection period (days)",1,30,int(lead)+1)
        with x3: info_cost=st.number_input("Cost of acquiring information",min_value=0.0,value=10.0,step=1.0)
        y1,y2=st.columns(2)
        with y1: underage=st.number_input("Cost per unit of under-ordering",min_value=.01,value=5.0,step=.5)
        with y2: overage=st.number_input("Cost per unit of over-ordering",min_value=.01,value=1.0,step=.1)
        voi=value_of_information_gamma_poisson(prior_shape=prior_strength,prior_rate=prior_rate,sample_days=sample_days,protection_days=protection_days,underage_cost=underage,overage_cost=overage,information_cost=info_cost,simulations=5000,seed=42)
        x1,x2,x3,x4=st.columns(4)
        with x1: metric_card("BASELINE EXPECTED LOSS",f"{voi['baseline_expected_loss']:.2f}")
        with x2: metric_card("INFORMED EXPECTED LOSS",f"{voi['informed_expected_loss']:.2f}")
        with x3: metric_card("GROSS VALUE OF INFO",f"{voi['gross_value_of_information']:.2f}")
        with x4: metric_card("NET VALUE OF INFO",f"{voi['net_value_of_information']:.2f}")
        if voi["acquire_information"]:
            st.success("Under these assumptions, acquiring information has positive estimated net value.")
        else:
            st.warning("Under these assumptions, the estimated information benefit does not cover its cost.")
        st.caption("Monte Carlo Bayesian value-of-sample-information experiment. It assumes a Gamma-Poisson process, known underage/overage costs and a sample arriving before the ordering decision. This is model-based, not an observed commercial value.")
        st.download_button("Export Bayesian capital and information results",pd.DataFrame([voi]).to_csv(index=False).encode("utf-8"),"inventra_capital_information_results.csv")

elif page == "Experiment studio":
    st.markdown('<div class="hero"><div class="eyebrow">05 / Stress-test the system</div><h1>Experiment studio</h1><p>Probe demand shifts, capital scarcity and supplier delays. See where a chosen policy becomes fragile.</p></div>',unsafe_allow_html=True)
    if daily is None:
        st.info("Import a sales file in the sidebar to begin.")
    elif len(daily)<30:
        st.warning("At least 30 daily observations are required for the experiment studio.")
    else:
        st.markdown("#### Demand regime diagnostics")
        z1,z2=st.columns(2)
        with z1: shift_window=st.slider("Rolling diagnostic window",5,min(60,len(daily)//2),14)
        with z2: shift_threshold=st.slider("Standardised deviation threshold",1.0,4.0,2.0,.25)
        shifts=detect_demand_shifts(daily.to_numpy(),window=shift_window,threshold=shift_threshold)
        flagged=int(shifts["Shift flag"].sum())
        a,b,c=st.columns(3)
        with a: metric_card("FLAGGED OBSERVATIONS",f"{flagged:,}")
        with b: metric_card("BASELINE MEAN",f"{shifts['Baseline mean'].iloc[0]:,.2f}")
        with c: metric_card("FLAG RATE",f"{flagged/len(shifts)*100:.1f}%")
        fig=go.Figure()
        fig.add_trace(go.Scatter(x=daily.index,y=daily.values,name="Observed sales",line=dict(color="#17251f",width=1.5)))
        fig.add_trace(go.Scatter(x=daily.index,y=shifts[f"{shift_window}-day rolling mean"],name="Rolling mean",line=dict(color="#27956c",width=2)))
        flagged_rows=shifts[shifts["Shift flag"]]
        fig.add_trace(go.Scatter(x=daily.index[flagged_rows["Observation"].astype(int)],y=flagged_rows["Actual demand"],mode="markers",name="Shift flag",marker=dict(color="#d18b35",size=7)))
        st.plotly_chart(chart_theme(fig,350),use_container_width=True)
        st.caption("Flags identify deviations from an initial baseline under a simple rolling-mean rule. They are diagnostic alerts, not proof of a statistically confirmed regime change.")
        with st.expander("View regime diagnostic table"):
            st.dataframe(shifts.round(3),hide_index=True,use_container_width=True)
            st.download_button("Export regime diagnostics",shifts.to_csv(index=False).encode("utf-8"),"inventra_regime_diagnostics.csv")
        st.markdown("---")
        st.markdown("#### Capital and lead-time stress test")
        st.write("Select a policy on validation data, then hold its forecasting method and safety-stock setting fixed while varying opening cash and supplier lead time.")
        a,b,c=st.columns(3)
        with a: base_cash=st.number_input("Base opening cash",min_value=0.0,value=1000.0,step=100.0,key="stress_cash")
        with b: stress_cost=st.number_input("Unit purchase cost",min_value=.01,value=1.0,step=.1,key="stress_cost")
        with c: stress_price=st.number_input("Selling price",min_value=0.0,value=1.79,step=.1,key="stress_price")
        d,e=st.columns(2)
        with d: stress_holding=st.number_input("Holding cost / unit / day",min_value=0.0,value=.05,step=.01,key="stress_hold")
        with e: stress_target=st.slider("Validation fill-rate target (%)",50,99,80,key="stress_target")
        de=int(len(daily)*.6); ve=int(len(daily)*.8)
        dev=daily.iloc[:de].to_numpy(); val=daily.iloc[de:ve].to_numpy()
        hist=daily.iloc[:ve].to_numpy(); test=daily.iloc[ve:].to_numpy()
        if len(dev)>=10 and len(val)>=5 and len(test)>=5:
            _,rec=evaluate_policies(dev,val,opening_cash=base_cash,opening_inventory=0,unit_cost=stress_cost,selling_price=stress_price,daily_holding_cost=stress_holding,lead_time=2,service_target=stress_target,inventory_recovery=.75,safety_stock_grid=range(0,501,50))
            policy=rec["selected"]
            cash_levels=sorted(set([max(0.0,base_cash*.5),base_cash,base_cash*1.5,base_cash*2]))
            lead_levels=[0,1,2,4,6]
            rows=[]
            for cap in cash_levels:
                for lt in lead_levels:
                    sim=simulate_policy(hist,test,method=policy["method"],safety_stock=policy["safety_stock"],opening_cash=cap,opening_inventory=0,unit_cost=stress_cost,selling_price=stress_price,daily_holding_cost=stress_holding,lead_time=lt,inventory_recovery=.75)
                    rows.append({"Opening cash":cap,"Lead time":lt,"Fill rate (%)":sim.fill_rate,"Terminal wealth":sim.terminal_wealth,"Unfilled demand":sim.stockout_units})
            stress=pd.DataFrame(rows)
            st.info(f"Frozen validation-selected policy: {policy['method']} · Safety stock: {policy['safety_stock']:.0f}.")
            heat=px.density_heatmap(stress,x="Lead time",y="Opening cash",z="Fill rate (%)",text_auto=".1f",color_continuous_scale="Greens")
            st.plotly_chart(chart_theme(heat,350),use_container_width=True)
            st.dataframe(stress.round(2),hide_index=True,use_container_width=True)
            st.download_button("Export capital stress test",stress.to_csv(index=False).encode("utf-8"),"inventra_capital_leadtime_stress.csv")
        else:
            st.warning("Insufficient observations for the 60/20/20 stress-test split.")

elif page == "Research export":
    st.markdown('<div class="hero"><div class="eyebrow">06 / Turn analysis into evidence</div><h1>Research export</h1><p>Generate reproducible tables and a methodology snapshot for your paper. Every result stays tied to its assumptions.</p></div>',unsafe_allow_html=True)
    if daily is None:
        st.info("Import a sales file in the sidebar to generate research outputs.")
    elif len(daily)<30:
        st.warning("At least 30 daily observations are required for the research export.")
    else:
        scores,preds=rolling_origin_backtest(daily.to_numpy(),initial_window=max(20,int(len(daily)*.6)))
        stats=pd.DataFrame({"Statistic":["Observations","Start date","End date","Total recorded sales","Mean daily sales","Median daily sales","Daily standard deviation","Zero-sales days (%)"],"Value":[len(daily),str(daily.index.min().date()),str(daily.index.max().date()),float(daily.sum()),float(daily.mean()),float(daily.median()),float(daily.std()),float(daily.eq(0).mean()*100)]})
        st.markdown("#### Dataset profile")
        st.dataframe(stats,hide_index=True,use_container_width=True)
        st.markdown("#### Rolling-origin model comparison")
        st.dataframe(scores.round(3),hide_index=True,use_container_width=True)
        st.download_button("Download model comparison CSV",scores.to_csv(index=False).encode("utf-8"),"inventra_research_model_comparison.csv")
        st.download_button("Download all forecast predictions",preds.to_csv(index=False).encode("utf-8"),"inventra_research_predictions.csv")
        method_text=", ".join(FORECAST_METHODS)
        report=f"""# INVENTRA research run

## Dataset
- Selected product: {product}
- Daily observations: {len(daily)}
- Period: {daily.index.min().date()} to {daily.index.max().date()}
- Total recorded sales: {daily.sum():.2f}
- Mean daily sales: {daily.mean():.4f}
- Median daily sales: {daily.median():.4f}
- Daily standard deviation: {daily.std():.4f}
- Zero-sales days: {daily.eq(0).mean()*100:.2f}%

## Forecasting design
Expanding-window, one-step-ahead rolling-origin evaluation. Initial training window: {max(20,int(len(daily)*.6))} observations.
Models: {method_text}.
Metrics: MAE, RMSE, WAPE and MASE where defined.

## Model limitations
Recorded sales are not necessarily unconstrained demand. The transaction data do not contain verified stock on hand, procurement costs, supplier lead times, cash balances or actual stockout events. Inventory and capital outputs are simulations using user-entered assumptions. The Bayesian demand module assumes a Gamma-Poisson process; the value-of-information experiment assumes a sample is available before the ordering decision. Regime flags are diagnostics, not causal or definitive change-point evidence.

## Reproducibility
Save the uploaded source data, column mappings, product selection, model parameters and exported CSV files alongside this report. Report all data cleaning and assumptions in the paper. Do not describe simulated stockouts or wealth as observed business outcomes.
"""
        st.download_button("Download research run report (Markdown)",report.encode("utf-8"),"inventra_research_run.md","text/markdown",use_container_width=True)
        st.download_button("Download dataset profile CSV",stats.to_csv(index=False).encode("utf-8"),"inventra_dataset_profile.csv")

st.markdown('<div style="margin-top:42px;padding-top:14px;border-top:1px solid #e4eae4;color:#8a968e;font-size:10px;letter-spacing:.5px">INVENTRA · RESEARCH PROTOTYPE · MODEL OUTPUTS DEPEND ON USER-SUPPLIED ASSUMPTIONS</div>',unsafe_allow_html=True)
