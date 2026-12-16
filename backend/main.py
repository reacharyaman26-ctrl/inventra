"""FastAPI adapter for the existing INVENTRA research engine.

Uploads are processed in memory and are not persisted by this service.
Observed sales are not treated as observed inventory or stockout data.
"""
from __future__ import annotations

import gzip
import io
import json
import os
import sys
from typing import Any

import numpy as np
import pandas as pd
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from advanced_models import (FORECAST_METHODS, rolling_origin_backtest, detect_demand_shifts, forecast_demand, bayesian_poisson_reorder_point, value_of_information_gamma_poisson)
from inventra_engine import evaluate_policies, simulate_policy

app = FastAPI(title="INVENTRA API", version="0.1.0", description="Inventory intelligence and research API", docs_url="/api/docs", openapi_url="/api/openapi.json")
origins = os.getenv("INVENTRA_CORS_ORIGINS", "http://localhost:3000").split(",")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[x.strip() for x in origins if x.strip()],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


async def read_table(file: UploadFile) -> pd.DataFrame:
    name = (file.filename or "").lower()
    raw = await file.read()
    if len(raw) > 4 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Upload exceeds the 4 MB transfer limit. CSV files are compressed in your browser before upload; if the compressed file is still too large, filter the data or use a smaller export.")
    try:
        if name.endswith(".csv.gz"):
            return pd.read_csv(io.BytesIO(gzip.decompress(raw)))
        if name.endswith(".csv"):
            return pd.read_csv(io.BytesIO(raw))
        if name.endswith((".xlsx", ".xls")):
            return pd.read_excel(io.BytesIO(raw))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Could not read the uploaded file: {exc}") from exc
    raise HTTPException(status_code=400, detail="Upload a CSV or Excel file.")


def suggest(columns: list[str]) -> dict[str, str | None]:
    lower = {str(c).lower(): str(c) for c in columns}
    date = next((lower[k] for k in lower if any(w in k for w in ("date", "time", "day"))), None)
    product = next((lower[k] for k in lower if any(w in k for w in ("stockcode", "product", "sku", "item"))), None)
    quantity = next((lower[k] for k in lower if any(w in k for w in ("quantity", "qty", "units", "demand"))), None)
    return {"date": date, "product": product, "quantity": quantity}


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "inventra-api", "version": app.version}


@app.post("/api/inspect")
async def inspect(file: UploadFile = File(...)) -> dict[str, Any]:
    frame = await read_table(file)
    columns = [str(c) for c in frame.columns]
    hints = suggest(columns)
    products: list[str] = []
    product_col = hints["product"]
    if product_col and product_col in frame:
        products = frame[product_col].dropna().astype(str).drop_duplicates().head(500).tolist()
    return {
        "filename": file.filename,
        "rows": int(len(frame)),
        "columns": columns,
        "suggested": hints,
        "products": products,
        "preview": json.loads(frame.head(5).to_json(orient="records", date_format="iso")),
    }


@app.post("/api/analyze")
async def analyze(
    file: UploadFile = File(...),
    date_column: str = Form(...),
    product_column: str = Form(...),
    quantity_column: str = Form(...),
    selected_product: str = Form(...),
) -> dict[str, Any]:
    frame = await read_table(file)
    required = [date_column, product_column, quantity_column]
    missing = [c for c in required if c not in frame.columns]
    if missing:
        raise HTTPException(status_code=400, detail=f"Missing selected columns: {missing}")
    frame = frame.copy()
    frame["_date"] = pd.to_datetime(frame[date_column], errors="coerce", utc=True).dt.tz_convert(None)
    frame["_quantity"] = pd.to_numeric(frame[quantity_column], errors="coerce")
    frame["_product"] = frame[product_column].astype(str)
    frame = frame.dropna(subset=["_date", "_quantity"])
    frame = frame[(frame["_quantity"] > 0) & (frame["_product"] == str(selected_product))]
    if frame.empty:
        raise HTTPException(status_code=400, detail="No positive-quantity rows match this product and date mapping.")
    frame["_day"] = frame["_date"].dt.normalize()
    daily = frame.groupby("_day")["_quantity"].sum().sort_index()
    calendar = pd.date_range(daily.index.min(), daily.index.max(), freq="D")
    daily = daily.reindex(calendar, fill_value=0.0).astype(float)
    if len(daily) < 25:
        raise HTTPException(status_code=400, detail="At least 25 calendar observations are required for model validation.")
    initial_window = max(20, min(int(len(daily) * 0.6), len(daily) - 5))
    scores, predictions = rolling_origin_backtest(daily.to_numpy(), initial_window=initial_window, step=1)
    scores = json.loads(scores.to_json(orient="records"))
    best_method = str(scores[0]["Method"])
    best_predictions = predictions[predictions["Method"] == best_method]
    prediction_by_origin = {int(row["Origin"]): float(row["Forecast"]) for _, row in best_predictions.iterrows()}
    series = [
        {"day": d.strftime("%Y-%m-%d"), "demand": float(v), "forecast": prediction_by_origin.get(i)}
        for i, (d, v) in enumerate(daily.items())
    ]
    shifts = detect_demand_shifts(daily.to_numpy(), window=max(5, min(14, len(daily) // 2)), threshold=2.0)
    shift_records = json.loads(shifts.tail(90).to_json(orient="records"))
    weekday = daily.groupby(daily.index.day_name()).mean()
    weekday_order = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    histogram_counts, histogram_edges = np.histogram(daily.to_numpy(), bins=min(12, max(5, int(np.sqrt(len(daily))))))
    histogram = [{"range": f"{histogram_edges[i]:.0f}-{histogram_edges[i+1]:.0f}", "days": int(histogram_counts[i])} for i in range(len(histogram_counts))]
    latest_forecasts = {method: forecast_demand(daily.to_numpy(), method) for method in FORECAST_METHODS}
    return {
        "product": str(selected_product),
        "metrics": {
            "observations": int(len(daily)),
            "units": float(daily.sum()),
            "mean": float(daily.mean()),
            "median": float(daily.median()),
            "std": float(daily.std()),
            "zero_days": float(daily.eq(0).mean() * 100),
            "capital": None,
            "fill": None,
            "stock": None,
            "turnover": None,
        },
        "series": series,
        "forecast_metrics": scores,
        "best_method": best_method,
        "latest_forecasts": [{"method": method, "next_day_forecast": float(value)} for method, value in latest_forecasts.items()],
        "weekday_profile": [{"weekday": day, "average_demand": float(weekday[day]) if day in weekday.index else 0.0} for day in weekday_order],
        "demand_distribution": histogram,
        "shift_summary": {"flags": int(shifts["Shift flag"].fillna(False).sum()), "observations_checked": int(len(shifts)), "baseline_mean": float(shifts["Baseline mean"].iloc[0])},
        "shift_records": shift_records,
        "validation": {"design": "expanding-window rolling-origin, one-step-ahead", "initial_window": initial_window, "origins": int(len(predictions) // len(FORECAST_METHODS))},
        "limitations": [
            "Sales history does not reveal actual inventory, stockouts, supplier lead times or procurement costs.",
            "Zero demand is inserted only between the first and last observed transaction.",
            "Rolling-origin scores describe this dataset and validation design, not universal model superiority.",
            "Latest one-step forecasts are not multi-day replenishment plans.",
        ],
    }


@app.post("/api/capital-intelligence")
async def capital_intelligence(
    file: UploadFile = File(...),
    date_column: str = Form(...),
    product_column: str = Form(...),
    quantity_column: str = Form(...),
    selected_product: str = Form(...),
    lead_time: int = Form(7),
    service_level: float = Form(0.90),
    underage_cost: float = Form(5.0),
    overage_cost: float = Form(1.0),
    information_cost: float = Form(0.0),
) -> dict[str, Any]:
    frame = await read_table(file)
    required = [date_column, product_column, quantity_column]
    if any(c not in frame.columns for c in required):
        raise HTTPException(status_code=400, detail="One or more selected columns do not exist.")
    frame = frame.copy()
    frame["_date"] = pd.to_datetime(frame[date_column], errors="coerce", utc=True).dt.tz_convert(None)
    frame["_quantity"] = pd.to_numeric(frame[quantity_column], errors="coerce")
    frame["_product"] = frame[product_column].astype(str)
    frame = frame.dropna(subset=["_date", "_quantity"])
    frame = frame[(frame["_quantity"] > 0) & (frame["_product"] == str(selected_product))]
    if frame.empty:
        raise HTTPException(status_code=400, detail="No positive-quantity observations match this product.")
    frame["_day"] = frame["_date"].dt.normalize()
    daily = frame.groupby("_day")["_quantity"].sum().sort_index()
    daily = daily.reindex(pd.date_range(daily.index.min(), daily.index.max(), freq="D"), fill_value=0.0).astype(float)
    if lead_time < 0 or not 0 < service_level < 1:
        raise HTTPException(status_code=400, detail="Lead time must be non-negative and service level between 0 and 1.")
    if not np.allclose(daily.to_numpy(), np.round(daily.to_numpy())):
        raise HTTPException(status_code=400, detail="The Gamma-Poisson count model requires integer daily demand.")
    history = daily.to_numpy(dtype=int)
    try:
        reorder = bayesian_poisson_reorder_point(history, lead_protection_days=max(1, lead_time + 1), service_level=service_level)
        voi = value_of_information_gamma_poisson(
            prior_shape=1.0 + float(history.sum()),
            prior_rate=1.0 + len(history),
            sample_days=7,
            protection_days=max(1, lead_time + 1),
            underage_cost=underage_cost,
            overage_cost=overage_cost,
            information_cost=information_cost,
            simulations=3000,
            seed=42,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Capital intelligence could not be calculated: {exc}") from exc
    return {
        "product": str(selected_product),
        "bayesian_reorder": reorder,
        "value_of_information": voi,
        "assumptions": [
            "Gamma-Poisson demand assumes a constant latent daily rate and conditionally independent counts.",
            "The information experiment is a simulated seven-day sample, not a real data purchase.",
            "Neither output accounts for unobserved stockouts, supplier reliability or changing demand regimes.",
        ],
    }


@app.post("/api/optimise")
async def optimise(
    file: UploadFile = File(...),
    date_column: str = Form(...),
    product_column: str = Form(...),
    quantity_column: str = Form(...),
    selected_product: str = Form(...),
    opening_cash: float = Form(...),
    opening_inventory: float = Form(0),
    unit_cost: float = Form(...),
    selling_price: float = Form(...),
    daily_holding_cost: float = Form(0),
    lead_time: int = Form(7),
    service_target: float = Form(90),
    inventory_recovery: float = Form(1.0),
) -> dict[str, Any]:
    frame = await read_table(file)
    required = [date_column, product_column, quantity_column]
    missing = [c for c in required if c not in frame.columns]
    if missing:
        raise HTTPException(status_code=400, detail=f"Missing selected columns: {missing}")
    frame = frame.copy()
    frame["_date"] = pd.to_datetime(frame[date_column], errors="coerce", utc=True).dt.tz_convert(None)
    frame["_quantity"] = pd.to_numeric(frame[quantity_column], errors="coerce")
    frame["_product"] = frame[product_column].astype(str)
    frame = frame.dropna(subset=["_date", "_quantity"])
    frame = frame[(frame["_quantity"] > 0) & (frame["_product"] == str(selected_product))]
    if frame.empty:
        raise HTTPException(status_code=400, detail="No positive-quantity rows match this product.")
    frame["_day"] = frame["_date"].dt.normalize()
    daily = frame.groupby("_day")["_quantity"].sum().sort_index()
    daily = daily.reindex(pd.date_range(daily.index.min(), daily.index.max(), freq="D"), fill_value=0.0).astype(float)
    if len(daily) < 40:
        raise HTTPException(status_code=400, detail="At least 40 daily observations are required for the three-way evaluation.")
    if opening_cash < 0 or opening_inventory < 0 or unit_cost <= 0 or selling_price < 0 or daily_holding_cost < 0 or lead_time < 0 or not 0 <= service_target <= 100 or not 0 <= inventory_recovery <= 1:
        raise HTTPException(status_code=400, detail="Check the financial assumptions, lead time and service target.")
    values = daily.to_numpy(dtype=float)
    train_end = int(len(values) * 0.6)
    validation_end = int(len(values) * 0.8)
    train = values[:train_end]
    validation = values[train_end:validation_end]
    holdout = values[validation_end:]
    try:
        candidates, selection = evaluate_policies(
            train, validation,
            opening_cash=opening_cash,
            opening_inventory=opening_inventory,
            unit_cost=unit_cost,
            selling_price=selling_price,
            daily_holding_cost=daily_holding_cost,
            lead_time=lead_time,
            service_target=service_target,
            inventory_recovery=inventory_recovery,
            safety_stock_grid=range(0, 401, 50),
        )
        chosen = selection["selected"]
        final = simulate_policy(
            np.concatenate([train, validation]), holdout,
            method=str(chosen["method"]),
            safety_stock=float(chosen["safety_stock"]),
            opening_cash=opening_cash,
            opening_inventory=opening_inventory,
            unit_cost=unit_cost,
            selling_price=selling_price,
            daily_holding_cost=daily_holding_cost,
            lead_time=lead_time,
            inventory_recovery=inventory_recovery,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Optimisation could not be completed: {exc}") from exc
    candidate_json = __import__("json").loads(candidates.head(12).to_json(orient="records"))
    return {
        "product": str(selected_product),
        "selection": __import__("json").loads(pd.Series(selection).to_json()),
        "selected_policy": {
            "method": str(chosen["method"]),
            "safety_stock": float(chosen["safety_stock"]),
            "validation_fill_rate": float(chosen["fill_rate"]),
            "validation_terminal_wealth": float(chosen["terminal_wealth"]),
        },
        "final_holdout": final.__dict__,
        "validation_candidates": candidate_json,
        "evaluation_design": {
            "development_days": int(len(train)),
            "validation_days": int(len(validation)),
            "final_holdout_days": int(len(holdout)),
            "selection_rule": "Select on validation only; evaluate the frozen policy once on the final chronological holdout.",
        },
        "warning": "Results are simulated under user-supplied costs, cash, opening inventory and lead time. They are not observed business savings. Repeatedly changing assumptions after inspecting holdout results invalidates the holdout.",
    }
