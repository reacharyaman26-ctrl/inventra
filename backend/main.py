"""FastAPI adapter for the existing INVENTRA research engine.

Uploads are processed in memory and are not persisted by this service.
Observed sales are not treated as observed inventory or stockout data.
"""
from __future__ import annotations

import csv
import gzip
import hashlib
import io
import json
import os
import sys
import zipfile
from typing import Any

import numpy as np
import pandas as pd
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from fastapi.middleware.cors import CORSMiddleware

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from advanced_models import (FORECAST_METHODS, rolling_origin_backtest, detect_demand_shifts, forecast_demand, bayesian_poisson_reorder_point, value_of_information_gamma_poisson)
from inventra_engine import evaluate_policies, simulate_policy
from dynamic_engine import compare_information_policies, paired_bootstrap_effects
from portfolio_engine import optimise_portfolio
from supplier_engine import analyse_supplier_history

app = FastAPI(title="INVENTRA API", version="0.1.0", description="Inventory intelligence and research API", docs_url="/api/docs", openapi_url="/api/openapi.json")
origins = os.getenv("INVENTRA_CORS_ORIGINS", "http://localhost:3000").split(",")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[x.strip() for x in origins if x.strip()],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


MAX_UPLOAD_BYTES = 4 * 1024 * 1024
MAX_EXPANDED_UPLOAD_BYTES = 32 * 1024 * 1024
MAX_XLSX_MEMBERS = 1000


async def read_table(file: UploadFile) -> pd.DataFrame:
    name = (file.filename or "").lower()
    raw = await file.read()
    if len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Upload exceeds the 4 MB transfer limit. CSV files are compressed in your browser before upload; if the compressed file is still too large, filter the data or use a smaller export.")
    try:
        if name.endswith(".csv.gz"):
            with gzip.GzipFile(fileobj=io.BytesIO(raw), mode="rb") as compressed:
                expanded = compressed.read(MAX_EXPANDED_UPLOAD_BYTES + 1)
            if len(expanded) > MAX_EXPANDED_UPLOAD_BYTES:
                raise HTTPException(status_code=413, detail="Expanded upload exceeds the 32 MB processing limit. Filter the data or use a smaller export.")
            return pd.read_csv(io.BytesIO(expanded))
        if name.endswith(".csv"):
            return pd.read_csv(io.BytesIO(raw))
        if name.endswith(".xlsx"):
            with zipfile.ZipFile(io.BytesIO(raw)) as archive:
                members = archive.infolist()
                expanded_size = sum(member.file_size for member in members)
                if len(members) > MAX_XLSX_MEMBERS or expanded_size > MAX_EXPANDED_UPLOAD_BYTES:
                    raise HTTPException(status_code=413, detail="Expanded Excel workbook exceeds the processing limits.")
            return pd.read_excel(io.BytesIO(raw))
        if name.endswith(".xls"):
            return pd.read_excel(io.BytesIO(raw))
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Could not read the uploaded file: {exc}") from exc
    raise HTTPException(status_code=400, detail="Upload a CSV or Excel file.")


def _require_distinct_columns(columns: list[str], context: str) -> None:
    if (any(not isinstance(column, str) or not column.strip() for column in columns)
            or len(set(columns)) != len(columns)):
        raise HTTPException(
            status_code=400,
            detail=f"Choose a different, non-empty dataset column for each {context} field.",
        )


def suggest(columns: list[str]) -> dict[str, str | None]:
    lower = {str(c).lower(): str(c) for c in columns}
    date = next((lower[k] for k in lower if any(w in k for w in ("date", "time", "day"))), None)
    product = next((lower[k] for k in lower if any(w in k for w in ("stockcode", "product", "sku", "item"))), None)
    quantity = next((lower[k] for k in lower if any(w in k for w in ("quantity", "qty", "units", "demand"))), None)
    return {"date": date, "product": product, "quantity": quantity}


@app.get("/api/health")
def health() -> dict[str, str]:
    return {
        "status": "ok",
        "service": "inventra-api",
        "version": app.version,
        "commit": os.getenv("VERCEL_GIT_COMMIT_SHA") or os.getenv("GIT_COMMIT_SHA") or "unknown",
        "ref": os.getenv("VERCEL_GIT_COMMIT_REF") or os.getenv("GIT_BRANCH") or "unknown",
    }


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
    input_rows = int(len(frame))
    required = [date_column, product_column, quantity_column]
    _require_distinct_columns(required, "sales mapping")
    missing = [c for c in required if c not in frame.columns]
    if missing:
        raise HTTPException(status_code=400, detail=f"Missing selected columns: {missing}")
    frame = frame.copy()
    frame["_date"] = pd.to_datetime(frame[date_column], errors="coerce", utc=True).dt.tz_convert(None)
    frame["_quantity"] = pd.to_numeric(frame[quantity_column], errors="coerce")
    frame["_product"] = frame[product_column].astype(str)
    frame = frame.dropna(subset=["_date", "_quantity", product_column])
    # Reject NaN and +/- infinity before aggregation; non-finite quantities
    # can otherwise poison demand statistics and downstream forecasts.
    frame = frame[np.isfinite(frame["_quantity"].to_numpy(dtype=float))]
    frame = frame[(frame["_quantity"] > 0) & (frame["_product"] == str(selected_product))]
    valid_rows = int(len(frame))
    if frame.empty:
        raise HTTPException(status_code=400, detail="No positive-quantity rows match this product and date mapping.")
    frame["_day"] = frame["_date"].dt.normalize()
    daily = frame.groupby("_day")["_quantity"].sum().sort_index()
    calendar = pd.date_range(daily.index.min(), daily.index.max(), freq="D")
    daily = daily.reindex(calendar, fill_value=0.0).astype(float)
    if len(daily) < 25:
        raise HTTPException(status_code=400, detail="At least 25 calendar observations are required for model validation.")
    nonzero_demand = daily[daily > 0]
    adi = float(len(daily) / len(nonzero_demand)) if len(nonzero_demand) else None
    positive_cv2 = (
        float((nonzero_demand.std(ddof=1) / nonzero_demand.mean()) ** 2)
        if len(nonzero_demand) >= 2 and nonzero_demand.mean() > 0 else None
    )
    if adi is None or positive_cv2 is None:
        demand_class = "insufficient non-zero observations"
    elif adi < 1.32 and positive_cv2 < 0.49:
        demand_class = "smooth"
    elif adi >= 1.32 and positive_cv2 < 0.49:
        demand_class = "intermittent"
    elif adi < 1.32 and positive_cv2 >= 0.49:
        demand_class = "erratic"
    else:
        demand_class = "lumpy"
    initial_window = max(20, min(int(len(daily) * 0.6), len(daily) - 5))
    scores, predictions = rolling_origin_backtest(daily.to_numpy(), initial_window=initial_window, step=1)
    scores = json.loads(scores.to_json(orient="records"))
    forecast_export = predictions.copy()
    forecast_export["Date"] = [
        daily.index[int(origin)].strftime("%Y-%m-%d")
        for origin in forecast_export["Origin"]
    ]
    forecast_predictions = json.loads(
        forecast_export[[
            "Date", "Origin", "Method", "Actual", "Forecast",
            "Lower 80", "Upper 80", "Lower 95", "Upper 95",
            "Training observations"
        ]]
        .to_json(orient="records")
    )
    # Separate method selection from a final chronological holdout.
    final_holdout: dict[str, Any]
    n_observations = len(daily)
    training_end = max(20, int(n_observations * 0.60))
    validation_end = max(training_end + 5, int(n_observations * 0.80))
    if n_observations - validation_end >= 5 and validation_end > training_end:
        validation_scores, validation_predictions = rolling_origin_backtest(
            daily.iloc[:validation_end].to_numpy(),
            initial_window=training_end,
            step=1,
        )
        holdout_method = str(validation_scores.iloc[0]["Method"])
        calibration = validation_predictions.loc[
            validation_predictions["Method"] == holdout_method, "Actual"
        ].to_numpy(dtype=float) - validation_predictions.loc[
            validation_predictions["Method"] == holdout_method, "Forecast"
        ].to_numpy(dtype=float)
        calibration_errors = list(calibration)
        holdout_rows = []
        for origin in range(validation_end, n_observations):
            history = daily.iloc[:origin].to_numpy(dtype=float)
            point_forecast = float(forecast_demand(history, holdout_method))
            actual_value = float(daily.iloc[origin])
            row = {
                "Date": daily.index[origin].strftime("%Y-%m-%d"),
                "Origin": int(origin),
                "Method": holdout_method,
                "Actual": actual_value,
                "Forecast": point_forecast,
                "Training observations": int(origin),
                "Lower 80": None, "Upper 80": None,
                "Lower 95": None, "Upper 95": None,
            }
            if len(calibration_errors) >= 5:
                q10, q90 = np.quantile(calibration_errors, [0.10, 0.90])
                q025, q975 = np.quantile(calibration_errors, [0.025, 0.975])
                row["Lower 80"] = max(0.0, point_forecast + float(q10))
                row["Upper 80"] = max(0.0, point_forecast + float(q90))
                row["Lower 95"] = max(0.0, point_forecast + float(q025))
                row["Upper 95"] = max(0.0, point_forecast + float(q975))
            holdout_rows.append(row)
            calibration_errors.append(actual_value - point_forecast)
        holdout_frame = pd.DataFrame(holdout_rows)
        holdout_errors = holdout_frame["Actual"].to_numpy() - holdout_frame["Forecast"].to_numpy()
        valid80 = holdout_frame["Lower 80"].notna()
        valid95 = holdout_frame["Lower 95"].notna()
        holdout_metrics = {
            "MAE": float(np.mean(np.abs(holdout_errors))),
            "RMSE": float(np.sqrt(np.mean(holdout_errors ** 2))),
            "Bias (forecast - actual)": float(np.mean(-holdout_errors)),
            "WAPE (%)": float(100 * np.sum(np.abs(holdout_errors)) / max(np.sum(holdout_frame["Actual"]), 1.0)),
            "MASE": float(np.mean(np.abs(holdout_errors)) / np.mean(np.abs(np.diff(daily.iloc[:training_end].to_numpy(dtype=float))))) if training_end > 1 and np.mean(np.abs(np.diff(daily.iloc[:training_end].to_numpy(dtype=float)))) > 0 else None,
            "80% interval coverage (%)": float(100 * ((holdout_frame.loc[valid80, "Actual"] >= holdout_frame.loc[valid80, "Lower 80"]) & (holdout_frame.loc[valid80, "Actual"] <= holdout_frame.loc[valid80, "Upper 80"])).mean()) if valid80.any() else None,
            "95% interval coverage (%)": float(100 * ((holdout_frame.loc[valid95, "Actual"] >= holdout_frame.loc[valid95, "Lower 95"]) & (holdout_frame.loc[valid95, "Actual"] <= holdout_frame.loc[valid95, "Upper 95"])).mean()) if valid95.any() else None,
            "Interval origins": int(valid80.sum()),
        }
        final_holdout = {
            "available": True,
            "design": "Chronological training and validation windows followed by an untouched final holdout; target proportions are 60% / 20% / 20%, with minimum training and holdout windows of 20 and five observations.",
            "training_observations": int(training_end),
            "validation_observations": int(validation_end - training_end),
            "holdout_observations": int(n_observations - validation_end),
            "selected_method": holdout_method,
            "validation_method_scores": json.loads(validation_scores.to_json(orient="records")),
            "metrics": holdout_metrics,
            "predictions": holdout_rows,
            "interpretation": "The method is selected using validation data only. Holdout observations are evaluated once in chronological order with expanding history; do not retune against this holdout.",
        }
    else:
        final_holdout = {
            "available": False,
            "reason": "At least five untouched holdout observations after a minimum training and validation window are required. Use a longer series for a final holdout test.",
        }
    best_method = str(scores[0]["Method"])
    best_predictions = predictions[predictions["Method"] == best_method]
    def finite_or_none(value):
        return float(value) if pd.notna(value) and np.isfinite(value) else None
    prediction_by_origin = {
        int(row["Origin"]): {
            "forecast": finite_or_none(row["Forecast"]),
            "lower_80": finite_or_none(row["Lower 80"]),
            "upper_80": finite_or_none(row["Upper 80"]),
            "lower_95": finite_or_none(row["Lower 95"]),
            "upper_95": finite_or_none(row["Upper 95"]),
        }
        for _, row in best_predictions.iterrows()
    }
    series = []
    for i, (day, value) in enumerate(daily.items()):
        prediction = prediction_by_origin.get(i, {})
        lower80, upper80 = prediction.get("lower_80"), prediction.get("upper_80")
        series.append({
            "day": day.strftime("%Y-%m-%d"),
            "demand": float(value),
            "forecast": prediction.get("forecast"),
            "lower_80": lower80,
            "upper_80": upper80,
            "interval_80_width": max(0.0, upper80 - lower80) if lower80 is not None and upper80 is not None else None,
            "lower_95": prediction.get("lower_95"),
            "upper_95": prediction.get("upper_95"),
        })
    shifts = detect_demand_shifts(daily.to_numpy(), window=max(5, min(14, len(daily) // 2)), threshold=2.0)
    shift_records = json.loads(shifts.tail(90).to_json(orient="records"))
    weekday = daily.groupby(daily.index.day_name()).mean()
    weekday_order = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    histogram_counts, histogram_edges = np.histogram(daily.to_numpy(), bins=min(12, max(5, int(np.sqrt(len(daily))))))
    histogram = [{"range": f"{histogram_edges[i]:.0f}-{histogram_edges[i+1]:.0f}", "days": int(histogram_counts[i])} for i in range(len(histogram_counts))]
    latest_forecasts = {method: forecast_demand(daily.to_numpy(), method) for method in FORECAST_METHODS}
    return {
        "product": str(selected_product),
        "date_range": {
            "start": daily.index.min().strftime("%Y-%m-%d"),
            "end": daily.index.max().strftime("%Y-%m-%d"),
        },
        "data_quality": {
            "input_rows": input_rows,
            "valid_selected_sku_rows": valid_rows,
            "excluded_rows": input_rows - valid_rows,
            "date_column": date_column,
            "product_column": product_column,
            "quantity_column": quantity_column,
            "cleaning_rules": [
                "Exclude invalid dates, missing product identifiers, missing/non-numeric quantities and non-positive quantities.",
                "Retain only the selected SKU.",
                "Aggregate positive quantities to daily totals and insert zero days only between first and last valid transaction.",
            ],
        },
        "demand_pattern": {
            "classification": demand_class,
            "average_demand_interval": adi,
            "positive_demand_cv_squared": positive_cv2,
            "positive_observations": int(len(nonzero_demand)),
            "classification_method": "ADI/CV² thresholds: 1.32 and 0.49",
        },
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
        "forecast_predictions": forecast_predictions,
        "final_holdout": final_holdout,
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
    _require_distinct_columns(required, "sales mapping")
    if any(c not in frame.columns for c in required):
        raise HTTPException(status_code=400, detail="One or more selected columns do not exist.")
    frame = frame.copy()
    frame["_date"] = pd.to_datetime(frame[date_column], errors="coerce", utc=True).dt.tz_convert(None)
    frame["_quantity"] = pd.to_numeric(frame[quantity_column], errors="coerce")
    frame["_product"] = frame[product_column].astype(str)
    frame = frame.dropna(subset=["_date", "_quantity"])
    frame = frame[np.isfinite(frame["_quantity"].to_numpy(dtype=float))]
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



@app.post("/api/analyze-multiple")
async def analyze_multiple(
    file: UploadFile = File(...),
    date_column: str = Form(...),
    product_column: str = Form(...),
    quantity_column: str = Form(...),
    max_products: int = Form(20),
) -> dict[str, Any]:
    """Cross-SKU rolling-origin forecast study with training-period-only selection."""
    if isinstance(max_products, bool) or max_products < 2 or max_products > 30:
        raise HTTPException(status_code=400, detail="Select between 2 and 30 SKUs.")
    frame = await read_table(file)
    input_rows = int(len(frame))
    _require_distinct_columns(
        [date_column, product_column, quantity_column], "multi-SKU sales mapping"
    )
    missing = [column for column in (date_column, product_column, quantity_column) if column not in frame.columns]
    if missing:
        raise HTTPException(status_code=400, detail=f"Missing selected columns: {missing}")
    frame = frame.copy()
    frame["_date"] = pd.to_datetime(frame[date_column], errors="coerce", utc=True).dt.tz_convert(None)
    frame["_quantity"] = pd.to_numeric(frame[quantity_column], errors="coerce")
    frame["_product"] = frame[product_column].astype(str)
    frame = frame.dropna(subset=["_date", "_quantity", product_column])
    frame = frame[np.isfinite(frame["_quantity"].to_numpy(dtype=float))]
    frame = frame[frame["_quantity"] > 0]
    valid_rows = int(len(frame))
    if frame.empty:
        raise HTTPException(status_code=400, detail="No valid positive-quantity product observations found.")
    profiles = []
    for sku, group in frame.groupby("_product", sort=False):
        daily = group.assign(_day=group["_date"].dt.normalize()).groupby("_day")["_quantity"].sum().sort_index()
        calendar = pd.date_range(daily.index.min(), daily.index.max(), freq="D")
        daily = daily.reindex(calendar, fill_value=0.0).astype(float)
        if len(daily) < 25:
            continue
        initial_window = max(20, min(int(len(daily) * 0.6), len(daily) - 5))
        nonzero = daily[daily > 0]
        adi = float(len(daily) / len(nonzero)) if len(nonzero) else None
        cv2 = float((nonzero.std(ddof=1) / nonzero.mean()) ** 2) if len(nonzero) >= 2 and nonzero.mean() > 0 else None
        if adi is None or cv2 is None:
            pattern = "insufficient non-zero observations"
        elif adi < 1.32 and cv2 < 0.49:
            pattern = "smooth"
        elif adi >= 1.32 and cv2 < 0.49:
            pattern = "intermittent"
        elif adi < 1.32 and cv2 >= 0.49:
            pattern = "erratic"
        else:
            pattern = "lumpy"
        profiles.append({
            "sku": str(sku), "daily": daily, "initial_window": initial_window,
            "training_units": float(daily.iloc[:initial_window].sum()),
            "total_units": float(daily.sum()), "observations": int(len(daily)),
            "zero_day_share": float(daily.eq(0).mean() * 100),
            "adi": adi, "cv2": cv2, "demand_pattern": pattern,
        })
    if len(profiles) < 2:
        raise HTTPException(status_code=400, detail="At least two SKUs with 25 or more calendar observations are required.")
    # SKU selection is based only on each series' initial training window.
    selected = sorted(profiles, key=lambda x: (-x["training_units"], x["sku"]))[:max_products]
    estimated_forecast_rows = sum(
        max(0, max(profile["initial_window"] + 5, int(len(profile["daily"]) * 0.8)) - profile["initial_window"]) * len(FORECAST_METHODS)
        + (len(profile["daily"]) - max(profile["initial_window"] + 5, int(len(profile["daily"]) * 0.8))
           if len(profile["daily"]) - max(profile["initial_window"] + 5, int(len(profile["daily"]) * 0.8)) >= 5 else 0)
        for profile in selected
    )
    forecast_row_budget = 100_000
    if estimated_forecast_rows > forecast_row_budget:
        raise HTTPException(
            status_code=413,
            detail=f"Selected SKUs would create {estimated_forecast_rows:,} forecast rows, above the {forecast_row_budget:,}-row export limit. Reduce the maximum SKU count or filter the date range.",
        )
    all_scores, all_predictions, sku_summary = [], [], []
    for profile in selected:
        daily = profile["daily"]
        validation_end = min(
            len(daily),
            max(profile["initial_window"] + 5, int(len(daily) * 0.8)),
        )
        scores, validation_predictions = rolling_origin_backtest(
            daily.iloc[:validation_end].to_numpy(),
            initial_window=profile["initial_window"],
            step=1,
        )
        scores = scores.copy()
        # Select the model using chronological validation performance, not the
        # registry's display order. MASE is scale-free within SKU; MAE is the
        # deterministic fallback when the training scale is zero.
        scores = scores.sort_values(
            ["MASE", "MAE"], ascending=[True, True], na_position="last"
        ).reset_index(drop=True)
        scores["SKU"] = profile["sku"]
        scores["Rank within SKU"] = np.arange(1, len(scores) + 1)
        validation_predictions = validation_predictions.copy()
        validation_predictions["SKU"] = profile["sku"]
        validation_predictions["Date"] = [
            daily.index[int(origin)].strftime("%Y-%m-%d")
            for origin in validation_predictions["Origin"]
        ]
        validation_predictions["split"] = "validation"
        best = scores.iloc[0]
        holdout_rows = []
        holdout_metrics = None
        holdout_count = len(daily) - validation_end
        if holdout_count >= 5:
            selected_method = str(best["Method"])
            selected_validation = validation_predictions[
                validation_predictions["Method"] == selected_method
            ]
            calibration_errors = list(
                selected_validation["Actual"].to_numpy(dtype=float)
                - selected_validation["Forecast"].to_numpy(dtype=float)
            )
            for origin in range(validation_end, len(daily)):
                forecast_value = float(forecast_demand(
                    daily.iloc[:origin].to_numpy(dtype=float), selected_method
                ))
                actual_value = float(daily.iloc[origin])
                row = {
                    "SKU": profile["sku"],
                    "Date": daily.index[origin].strftime("%Y-%m-%d"),
                    "Origin": int(origin),
                    "Method": selected_method,
                    "Actual": actual_value,
                    "Forecast": forecast_value,
                    "Training observations": int(origin),
                    "Lower 80": None, "Upper 80": None,
                    "Lower 95": None, "Upper 95": None,
                    "split": "holdout",
                }
                if len(calibration_errors) >= 5:
                    q10, q90 = np.quantile(calibration_errors, [0.10, 0.90])
                    q025, q975 = np.quantile(calibration_errors, [0.025, 0.975])
                    row["Lower 80"] = max(0.0, forecast_value + float(q10))
                    row["Upper 80"] = max(0.0, forecast_value + float(q90))
                    row["Lower 95"] = max(0.0, forecast_value + float(q025))
                    row["Upper 95"] = max(0.0, forecast_value + float(q975))
                holdout_rows.append(row)
                calibration_errors.append(actual_value - forecast_value)
            holdout_frame = pd.DataFrame(holdout_rows)
            holdout_errors = holdout_frame["Actual"].to_numpy() - holdout_frame["Forecast"].to_numpy()
            valid_interval = holdout_frame["Lower 80"].notna()
            holdout_metrics = {
                "MAE": float(np.mean(np.abs(holdout_errors))),
                "WAPE (%)": float(100 * np.sum(np.abs(holdout_errors)) / max(np.sum(holdout_frame["Actual"]), 1.0)),
                "80% interval coverage (%)": float(100 * ((holdout_frame.loc[valid_interval, "Actual"] >= holdout_frame.loc[valid_interval, "Lower 80"]) & (holdout_frame.loc[valid_interval, "Actual"] <= holdout_frame.loc[valid_interval, "Upper 80"])).mean()) if valid_interval.any() else None,
            }
        all_scores.append(scores)
        combined_predictions = pd.concat(
            [validation_predictions, pd.DataFrame(holdout_rows)],
            ignore_index=True,
        )
        all_predictions.append(combined_predictions)
        sku_summary.append({
            "SKU": profile["sku"], "Observations": profile["observations"],
            "Training window observations": profile["initial_window"],
            "Training units": profile["training_units"], "Total units": profile["total_units"],
            "Zero-day share (%)": profile["zero_day_share"],
            "ADI": profile["adi"], "CV squared": profile["cv2"],
            "Demand pattern": profile["demand_pattern"],
            "Best method": str(best["Method"]), "Best MAE": float(best["MAE"]),
            "Best WAPE (%)": float(best["WAPE (%)"]),
            "validation_methods": [
                {
                    "method": str(row["Method"]),
                    "rank": int(row["Rank within SKU"]),
                    "mae": float(row["MAE"]),
                    "mase": float(row["MASE"]) if pd.notna(row["MASE"]) else None,
                }
                for _, row in scores.iterrows()
            ],
            "Validation origins": int(best["Origins"]),
            "Holdout observations": int(len(holdout_rows)),
            "Holdout MAE": holdout_metrics["MAE"] if holdout_metrics else None,
            "Holdout WAPE (%)": holdout_metrics["WAPE (%)"] if holdout_metrics else None,
            "Holdout 80% coverage (%)": holdout_metrics["80% interval coverage (%)"] if holdout_metrics else None,
            "Start date": daily.index.min().strftime("%Y-%m-%d"),
            "End date": daily.index.max().strftime("%Y-%m-%d"),
        })
    score_frame = pd.concat(all_scores, ignore_index=True)
    method_summary = []
    for method, group in score_frame.groupby("Method", sort=False):
        interval_coverage = group["80% interval coverage (%)"].dropna()
        method_summary.append({
            "Method": str(method),
            "SKUs evaluated": int(group["SKU"].nunique()),
            "Mean MAE": float(group["MAE"].mean()),
            "Median MAE": float(group["MAE"].median()),
            "Median WAPE (%)": float(group["WAPE (%)"].median()),
            "Median MASE": float(group["MASE"].median()) if group["MASE"].notna().any() else None,
            "Mean rank": float(group["Rank within SKU"].mean()),
            "Best-SKU count": int((group["Rank within SKU"] == 1).sum()),
            "Mean 80% coverage (%)": float(interval_coverage.mean()) if len(interval_coverage) else None,
        })
    method_summary.sort(key=lambda row: (row["Mean rank"], row["Median MASE"] if row["Median MASE"] is not None else float("inf")))
    # Compare scale-free errors across SKUs. Raw MAE differences can be dominated
    # by high-volume products even when the test is paired by SKU.
    comparison_matrix = score_frame.pivot(index="SKU", columns="Method", values="MASE").dropna(axis=0, how="any")
    statistical_comparison: dict[str, Any]
    if len(comparison_matrix) >= 3 and comparison_matrix.shape[1] >= 3:
        from itertools import combinations
        from scipy.stats import friedmanchisquare, wilcoxon
        method_names = list(comparison_matrix.columns)
        friedman = friedmanchisquare(*[
            comparison_matrix[method].to_numpy(dtype=float) for method in method_names
        ])
        raw_tests = []
        for method_a, method_b in combinations(method_names, 2):
            difference = comparison_matrix[method_a] - comparison_matrix[method_b]
            try:
                p_value = float(wilcoxon(difference, zero_method="zsplit").pvalue)
            except ValueError:
                p_value = 1.0
            raw_tests.append({
                "method_a": method_a, "method_b": method_b,
                "median_mase_difference_a_minus_b": float(difference.median()),
                "p_value_raw": p_value,
            })
        order = np.argsort([item["p_value_raw"] for item in raw_tests])
        adjusted = [1.0] * len(raw_tests)
        running_adjusted = 0.0
        total_tests = len(raw_tests)
        for rank, index in enumerate(order):
            candidate = min(1.0, (total_tests - rank) * raw_tests[index]["p_value_raw"])
            running_adjusted = max(running_adjusted, candidate)
            adjusted[int(index)] = running_adjusted
        for index, item in enumerate(raw_tests):
            item["p_value_holm"] = float(adjusted[index])
        statistical_comparison = {
            "available": True,
            "number_of_skus": int(len(comparison_matrix)),
            "comparison_metric": "MASE (mean absolute scaled error), calculated and scaled within each SKU",
            "test": "Friedman test across complete SKU blocks; paired Wilcoxon signed-rank post-hoc tests with Holm correction",
            "friedman_statistic": float(friedman.statistic) if np.isfinite(friedman.statistic) else None,
            "friedman_p_value": float(friedman.pvalue) if np.isfinite(friedman.pvalue) else None,
            "pairwise_tests": raw_tests,
            "interpretation": "Exploratory cross-dataset inference over selected SKUs. It does not imply causal superiority or generalisation beyond the sampled products.",
        }
    else:
        statistical_comparison = {
            "available": False,
            "number_of_skus": int(len(comparison_matrix)),
            "reason": "At least three eligible SKUs are required for the exploratory Friedman and paired post-hoc comparison.",
        }
    prediction_frame = pd.concat(all_predictions, ignore_index=True)
    prediction_columns = [
        "SKU", "Date", "Origin", "Method", "Actual", "Forecast",
        "Lower 80", "Upper 80", "Lower 95", "Upper 95",
        "Training observations", "split",
    ]
    predictions_export = json.loads(
        prediction_frame[prediction_columns].to_json(orient="records")
    )
    return {
        "selection_rule": "Top SKUs by units in an initial training window targeted at 60% (minimum 20 observations, while leaving at least five validation origins). Methods are ranked on a chronological validation window, then the selected method is tested on a final holdout of at least five observations where available.",
        "data_quality": {
            "input_rows": input_rows,
            "valid_rows": valid_rows,
            "excluded_rows": input_rows - valid_rows,
            "date_column": date_column,
            "product_column": product_column,
            "quantity_column": quantity_column,
            "cleaning_rules": [
                "Exclude invalid dates, missing product identifiers, missing/non-numeric quantities and non-positive quantities.",
                "Aggregate positive quantities to daily SKU totals and insert zero days only between first and last valid transaction for each SKU.",
            ],
        },
        "max_products": max_products,
        "eligible_skus": len(profiles),
        "selected_skus": len(selected),
        "estimated_forecast_rows": estimated_forecast_rows,
        "forecast_row_budget": forecast_row_budget,
        "sku_summary": sku_summary,
        "method_summary": method_summary,
        "statistical_comparison": statistical_comparison,
        "forecast_predictions": predictions_export,
        "limitations": [
            "Cross-SKU comparisons use within-SKU MASE for scale-normalised inference; absolute MAE and WAPE remain descriptive because SKU demand scales differ.",
            "SKU selection uses only each SKU's initial training window, but eligibility requires at least 25 observations over its full available series.",
            "The training window targets 60% but enforces a 20-observation minimum and at least five validation origins; actual proportions therefore differ for short series.",
            "A final holdout is computed only when at least five observations remain after validation; shorter tails are not reported as a holdout.",
            "Each SKU is evaluated on its own date range and validation-origin count; these are not a common calendar holdout.",
            "Sales are observed transactions, not verified unconstrained demand or inventory availability.",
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
    _require_distinct_columns(required, "sales mapping")
    missing = [c for c in required if c not in frame.columns]
    if missing:
        raise HTTPException(status_code=400, detail=f"Missing selected columns: {missing}")
    frame = frame.copy()
    frame["_date"] = pd.to_datetime(frame[date_column], errors="coerce", utc=True).dt.tz_convert(None)
    frame["_quantity"] = pd.to_numeric(frame[quantity_column], errors="coerce")
    frame["_product"] = frame[product_column].astype(str)
    frame = frame.dropna(subset=["_date", "_quantity"])
    frame = frame[np.isfinite(frame["_quantity"].to_numpy(dtype=float))]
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


@app.post("/api/dynamic-experiment")
def dynamic_experiment(
    replications: int = Form(30),
    seed: int = Form(42),
    horizon: int = Form(45),
    opening_cash: float = Form(10000),
    opening_inventory: int = Form(0),
    unit_cost: float = Form(4),
    selling_price: float = Form(9),
    holding_cost: float = Form(0.02),
    lead_time: int = Form(3),
    service_level: float = Form(0.90),
    prior_shape: float = Form(4),
    prior_rate: float = Form(1),
    sample_days: int = Form(3),
    information_cost: float = Form(5),
    recovery_rate: float = Form(0.75),
    minimum_cash_reserve: float = Form(0.0),
) -> dict[str, Any]:
    """Paired Monte Carlo comparison of Bayesian information acquisition policies."""
    if replications < 2 or replications > 200:
        raise HTTPException(status_code=400, detail="Replications must be between 2 and 200.")
    if horizon < 2 or horizon > 365:
        raise HTTPException(status_code=400, detail="Horizon must be between 2 and 365 days.")
    try:
        detail, _ = compare_information_policies(
            replications=replications, seed=seed, horizon=horizon,
            opening_cash=opening_cash, opening_inventory=opening_inventory,
            unit_cost=unit_cost, selling_price=selling_price,
            holding_cost=holding_cost, lead_time=lead_time,
            service_level=service_level, prior_shape=prior_shape,
            prior_rate=prior_rate, sample_days=sample_days,
            information_cost=information_cost, recovery_rate=recovery_rate,
            minimum_cash_reserve=minimum_cash_reserve,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Dynamic experiment could not be completed: {exc}") from exc

    metrics = [
        "terminal_wealth", "fill_rate", "lost_sales", "procurement_cost",
        "holding_cost", "unpaid_holding_cost", "information_cost", "information_days",
        "censored_demand_days", "cash_constraint_days",
    ]
    policy_summary = []
    for policy, group in detail.groupby("policy", sort=False):
        row: dict[str, Any] = {"policy": str(policy), "replications": int(len(group))}
        for metric in metrics:
            row[metric + "_mean"] = float(group[metric].mean())
            row[metric + "_std"] = float(group[metric].std(ddof=1))
        policy_summary.append(row)
    paired_effects = paired_bootstrap_effects(detail, seed=seed + 991)
    return {
        "policy_summary": policy_summary,
        "paired_effects": paired_effects,
        # Replication-level observations are retained so the analysis can be
        # independently recomputed instead of relying only on rounded summaries.
        "replication_results": json.loads(detail.to_json(orient="records")),
        "reproducibility": {
            "code_version": os.getenv("VERCEL_GIT_COMMIT_SHA", os.getenv("GIT_COMMIT_SHA", "unknown")),
            "bootstrap_seed": seed + 991,
            "bootstrap_samples": 2000,
            "bootstrap_interval": "percentile 95%",
            "pairing_unit": "replication",
        },
        "configuration": {
            "replications": replications, "seed": seed, "horizon_days": horizon,
            "opening_cash": opening_cash, "opening_inventory": opening_inventory,
            "unit_cost": unit_cost, "selling_price": selling_price,
            "holding_cost": holding_cost, "lead_time": lead_time,
            "service_level": service_level, "prior_shape": prior_shape,
            "prior_rate": prior_rate, "sample_days": sample_days,
            "information_cost": information_cost, "recovery_rate": recovery_rate,
            "minimum_cash_reserve": minimum_cash_reserve,
        },
        "methodology": "Paired Monte Carlo: both policies share the same seed and latent demand rate in each replication. The information-enabled policy buys a sample only when estimated net value of information is positive.",
        "limitations": [
            "Stationary Gamma-Poisson demand is a simplifying baseline, not a fitted forecast for the uploaded sales history.",
            "The information-value decision is a Monte Carlo heuristic, not an exact Bellman-optimal action.",
            "The minimum cash reserve is an exogenous user-set floor; the model studies its sensitivity but does not optimise the reserve level.",
            "Stockouts censor routine sales observations; censored observations are excluded from posterior updates.",
            "All demand, costs, stockouts and wealth values are simulated, not observed business outcomes.",
        ],
    }





@app.post("/api/dynamic-regime-experiment")
def dynamic_regime_experiment(
    replications: int = Form(60),
    seed: int = Form(1200),
    horizon: int = Form(90),
    opening_cash: float = Form(10000),
    opening_inventory: int = Form(0),
    unit_cost: float = Form(4),
    selling_price: float = Form(9),
    holding_cost: float = Form(0.02),
    lead_time: int = Form(3),
    service_level: float = Form(0.90),
    prior_shape: float = Form(4),
    prior_rate: float = Form(1),
    sample_days: int = Form(3),
    information_cost: float = Form(5),
    recovery_rate: float = Form(0.75),
    regime_persistence: float = Form(0.90),
    regime_high_multiplier: float = Form(2.0),
    initial_high_probability: float = Form(0.25),
    minimum_cash_reserve: float = Form(0.0),
    posterior_discount: float = Form(1.0),
) -> dict[str, Any]:
    """Paired policy experiment under persistent two-state Markov demand regimes."""
    if isinstance(replications, bool) or replications < 2 or replications > 200:
        raise HTTPException(status_code=400, detail="Use between 2 and 200 replications.")
    if isinstance(horizon, bool) or horizon < 2 or horizon > 365:
        raise HTTPException(status_code=400, detail="Use a horizon between 2 and 365 days.")
    if not np.all(np.isfinite([regime_persistence, regime_high_multiplier, initial_high_probability])):
        raise HTTPException(status_code=400, detail="Regime parameters must be finite.")
    if not 0 <= regime_persistence <= 1 or regime_high_multiplier <= 1 or not 0 <= initial_high_probability <= 1:
        raise HTTPException(status_code=400, detail="Persistence and initial high probability must be in [0,1]; high-regime multiplier must exceed 1.")
    if not np.isfinite(posterior_discount) or not 0 < posterior_discount <= 1:
        raise HTTPException(status_code=400, detail="Posterior discount must be in (0,1].")
    config = {
        "horizon": horizon, "opening_cash": opening_cash,
        "opening_inventory": opening_inventory, "unit_cost": unit_cost,
        "selling_price": selling_price, "holding_cost": holding_cost,
        "lead_time": lead_time, "service_level": service_level,
        "prior_shape": prior_shape, "prior_rate": prior_rate,
        "sample_days": sample_days, "information_cost": information_cost,
        "recovery_rate": recovery_rate, "demand_process": "markov_regime_switching",
        "regime_persistence": regime_persistence,
        "regime_high_multiplier": regime_high_multiplier,
        "initial_high_probability": initial_high_probability,
        "minimum_cash_reserve": minimum_cash_reserve,
        "posterior_discount": posterior_discount,
    }
    try:
        detail, summary = compare_information_policies(
            replications=replications, seed=seed, **config
        )
        effects = paired_bootstrap_effects(detail, seed=seed + 991)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Regime experiment failed: {exc}") from exc
    return {
        "configuration": config,
        "seed": seed,
        "replications_per_policy": replications,
        "policy_summary": [
            {
                "policy": str(policy),
                **{f"{metric}_mean": float(group[metric].mean()) for metric in (
                    "terminal_wealth", "fill_rate", "lost_sales",
                    "information_cost", "unpaid_holding_cost", "censored_demand_days", "cash_constraint_days",
                    "high_regime_days", "low_regime_days"
                )}
            }
            for policy, group in detail.groupby("policy", sort=False)
        ],
        "paired_effects": effects,
        "replication_results": json.loads(detail.to_json(orient="records")),
        "interpretation": "Demand switches between a low state and a high state. Each state persists with the configured probability; a switch changes the multiplier. Demand learning uses exponentially discounted Gamma-Poisson evidence. A discount of 1 is stationary conjugate updating; lower values place less weight on older observations. This is a simple adaptive heuristic, not an optimally filtered hidden-Markov policy.",
    }


@app.post("/api/dynamic-model-robustness")
def dynamic_model_robustness(
    replications: int = Form(40),
    seed: int = Form(900),
    horizon: int = Form(60),
    opening_cash: float = Form(10000),
    opening_inventory: int = Form(0),
    unit_cost: float = Form(4),
    selling_price: float = Form(9),
    holding_cost: float = Form(0.02),
    lead_time: int = Form(3),
    service_level: float = Form(0.90),
    prior_shape: float = Form(4),
    prior_rate: float = Form(1),
    sample_days: int = Form(3),
    information_cost: float = Form(5),
    recovery_rate: float = Form(0.75),
    minimum_cash_reserve: float = Form(0.0),
    demand_dispersion: float = Form(5),
) -> dict[str, Any]:
    """Compare paired information policies under two alternative demand processes."""
    if replications < 2 or replications > 200 or horizon < 2 or horizon > 365:
        raise HTTPException(status_code=400, detail="Use 2-200 replications and a 2-365 day horizon.")
    if not np.isfinite(demand_dispersion) or demand_dispersion <= 0:
        raise HTTPException(status_code=400, detail="Demand dispersion must be positive and finite.")
    base = {
        "horizon": horizon, "opening_cash": opening_cash,
        "opening_inventory": opening_inventory, "unit_cost": unit_cost,
        "selling_price": selling_price, "holding_cost": holding_cost,
        "lead_time": lead_time, "service_level": service_level,
        "prior_shape": prior_shape, "prior_rate": prior_rate,
        "sample_days": sample_days, "information_cost": information_cost,
        "recovery_rate": recovery_rate,
        "minimum_cash_reserve": minimum_cash_reserve,
    }
    results = []
    for process in ("gamma_poisson", "overdispersed_negative_binomial"):
        try:
            detail, _ = compare_information_policies(
                replications=replications, seed=seed, demand_process=process,
                demand_dispersion=demand_dispersion, **base
            )
            effects = paired_bootstrap_effects(detail, seed=seed + 991)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"{process} failed: {exc}") from exc
        results.append({
            "demand_process": process,
            "mean_outcomes_by_policy": {
                str(policy): {
                    metric: float(group[metric].mean())
                    for metric in ("terminal_wealth", "fill_rate", "lost_sales", "unpaid_holding_cost", "censored_demand_days", "cash_constraint_days")
                }
                for policy, group in detail.groupby("policy", sort=False)
            },
            "paired_effects": effects,
            "replication_results": json.loads(detail.to_json(orient="records")),
        })
    return {
        "baseline_configuration": base,
        "demand_dispersion": demand_dispersion,
        "replications_per_policy_per_process": replications,
        "seed": seed,
        "results": results,
        "interpretation": "The overdispersed negative-binomial process adds day-level variance at the same conditional mean. Bayesian updating remains Gamma-Poisson, so this is a deliberate likelihood-misspecification robustness test, not a fitted model comparison.",
    }


@app.post("/api/dynamic-sensitivity")
def dynamic_sensitivity(
    parameter: str = Form(...),
    values_json: str = Form(...),
    replications: int = Form(40),
    seed: int = Form(700),
    horizon: int = Form(60),
    opening_cash: float = Form(10000),
    opening_inventory: int = Form(0),
    unit_cost: float = Form(4),
    selling_price: float = Form(9),
    holding_cost: float = Form(0.02),
    lead_time: int = Form(3),
    service_level: float = Form(0.90),
    prior_shape: float = Form(4),
    prior_rate: float = Form(1),
    sample_days: int = Form(3),
    information_cost: float = Form(5),
    recovery_rate: float = Form(0.75),
    minimum_cash_reserve: float = Form(0.0),
    demand_process: str = Form("gamma_poisson"),
    regime_persistence: float = Form(0.90),
    regime_high_multiplier: float = Form(2.0),
    initial_high_probability: float = Form(0.25),
    posterior_discount: float = Form(1.0),
) -> dict[str, Any]:
    """One-factor-at-a-time paired sensitivity analysis around a fixed baseline."""
    allowed = {
        "opening_cash", "information_cost", "sample_days", "lead_time",
        "service_level", "prior_shape", "prior_rate", "recovery_rate",
        "minimum_cash_reserve", "posterior_discount",
    }
    if parameter not in allowed:
        raise HTTPException(status_code=400, detail=f"Parameter must be one of: {', '.join(sorted(allowed))}.")
    if demand_process not in {"gamma_poisson", "markov_regime_switching"}:
        raise HTTPException(status_code=400, detail="Demand process must be gamma_poisson or markov_regime_switching.")
    if not np.all(np.isfinite([regime_persistence, regime_high_multiplier, initial_high_probability])) or not 0 <= regime_persistence <= 1 or regime_high_multiplier <= 1 or not 0 <= initial_high_probability <= 1:
        raise HTTPException(status_code=400, detail="Invalid Markov regime parameters.")
    if not np.isfinite(posterior_discount) or not 0 < posterior_discount <= 1:
        raise HTTPException(status_code=400, detail="Posterior discount must be in (0, 1].")
    if replications < 2 or replications > 200 or horizon < 2 or horizon > 365:
        raise HTTPException(status_code=400, detail="Use 2-200 replications and a 2-365 day horizon.")
    try:
        values = json.loads(values_json)
    except Exception as exc:
        raise HTTPException(status_code=400, detail="values_json must be a JSON array of numeric values.") from exc
    if not isinstance(values, list) or not 2 <= len(values) <= 12:
        raise HTTPException(status_code=400, detail="Provide between 2 and 12 sensitivity values.")
    try:
        numeric_values = [float(value) for value in values]
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail="All sensitivity values must be numeric.") from exc
    if not np.all(np.isfinite(numeric_values)) or len(set(numeric_values)) != len(numeric_values):
        raise HTTPException(status_code=400, detail="Sensitivity values must be finite and unique.")
    base = {
        "horizon": horizon, "opening_cash": opening_cash,
        "opening_inventory": opening_inventory, "unit_cost": unit_cost,
        "selling_price": selling_price, "holding_cost": holding_cost,
        "lead_time": lead_time, "service_level": service_level,
        "prior_shape": prior_shape, "prior_rate": prior_rate,
        "sample_days": sample_days, "information_cost": information_cost,
        "recovery_rate": recovery_rate,
        "minimum_cash_reserve": minimum_cash_reserve,
        "posterior_discount": posterior_discount,
        "demand_process": demand_process,
        "regime_persistence": regime_persistence,
        "regime_high_multiplier": regime_high_multiplier,
        "initial_high_probability": initial_high_probability,
    }
    bounds = {
        "opening_cash": lambda x: x >= 0,
        "minimum_cash_reserve": lambda x: x >= 0,
        "information_cost": lambda x: x >= 0,
        "sample_days": lambda x: x >= 1 and x.is_integer(),
        "lead_time": lambda x: x >= 0 and x.is_integer(),
        "service_level": lambda x: 0 < x < 1,
        "prior_shape": lambda x: x > 0,
        "prior_rate": lambda x: x > 0,
        "recovery_rate": lambda x: 0 <= x <= 1,
        "posterior_discount": lambda x: 0 < x <= 1,
    }
    if not all(bounds[parameter](value) for value in numeric_values):
        raise HTTPException(status_code=400, detail=f"Values are outside the valid domain for {parameter}.")
    results = []
    for index, value in enumerate(numeric_values):
        config = dict(base)
        config[parameter] = int(value) if parameter in {"sample_days", "lead_time"} else value
        try:
            detail, _ = compare_information_policies(
                replications=replications, seed=seed, **config
            )
            effects = paired_bootstrap_effects(detail, seed=seed + 991 + index)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Sensitivity value {value} failed: {exc}") from exc
        wealth = next(item for item in effects if item["metric"] == "terminal_wealth")
        fill = next(item for item in effects if item["metric"] == "fill_rate")
        lost = next(item for item in effects if item["metric"] == "lost_sales")
        results.append({
            "parameter_value": value,
            "mean_terminal_wealth_by_policy": {
                str(policy): float(group["terminal_wealth"].mean())
                for policy, group in detail.groupby("policy", sort=False)
            },
            "mean_fill_rate_by_policy": {
                str(policy): float(group["fill_rate"].mean())
                for policy, group in detail.groupby("policy", sort=False)
            },
            "mean_lost_sales_by_policy": {
                str(policy): float(group["lost_sales"].mean())
                for policy, group in detail.groupby("policy", sort=False)
            },
            "mean_censored_demand_days_by_policy": {
                str(policy): float(group["censored_demand_days"].mean())
                for policy, group in detail.groupby("policy", sort=False)
            },
            "mean_unpaid_holding_cost_by_policy": {
                str(policy): float(group["unpaid_holding_cost"].mean())
                for policy, group in detail.groupby("policy", sort=False)
            },
            "paired_effects": [
                wealth, fill, lost,
                next(item for item in effects if item["metric"] == "censored_demand_days"),
                next(item for item in effects if item["metric"] == "unpaid_holding_cost"),
            ],
            "replication_results": json.loads(detail.to_json(orient="records")),
        })
    return {
        "parameter": parameter,
        "baseline_configuration": base,
        "replications_per_policy_per_value": replications,
        "seed": seed,
        "results": results,
        "interpretation": "One factor changes at a time; all other baseline inputs are held fixed. Effects are conditional on the simulated model and are not empirical causal estimates.",
    }


@app.post("/api/dynamic-stress-test")
def dynamic_stress_test(
    replications: int = Form(40),
    seed: int = Form(100),
    horizon: int = Form(60),
    opening_cash: float = Form(10000),
    opening_inventory: int = Form(0),
    unit_cost: float = Form(4),
    selling_price: float = Form(9),
    holding_cost: float = Form(0.02),
    lead_time: int = Form(3),
    service_level: float = Form(0.90),
    prior_shape: float = Form(4),
    prior_rate: float = Form(1),
    sample_days: int = Form(3),
    information_cost: float = Form(5),
    recovery_rate: float = Form(0.75),
    minimum_cash_reserve: float = Form(0.0),
) -> dict[str, Any]:
    """Run paired policy comparisons under baseline, demand shock and liquidity stress."""
    if replications < 2 or replications > 200 or horizon < 4 or horizon > 365:
        raise HTTPException(status_code=400, detail="Use 2-200 replications and a 4-365 day horizon.")
    scenarios = [
        ("Baseline", opening_cash, 1.0, None),
        ("Demand shock (+50%)", opening_cash, 1.5, horizon // 2),
        ("Liquidity squeeze (-50% opening cash)", opening_cash * 0.5, 1.0, None),
        ("Combined shock", opening_cash * 0.5, 1.5, horizon // 2),
    ]
    output = []
    for index, (name, cash, multiplier, shock_day) in enumerate(scenarios):
        try:
            detail, _ = compare_information_policies(
                replications=replications, seed=seed, horizon=horizon,
                opening_cash=cash, opening_inventory=opening_inventory,
                unit_cost=unit_cost, selling_price=selling_price,
                holding_cost=holding_cost, lead_time=lead_time,
                service_level=service_level, prior_shape=prior_shape,
                prior_rate=prior_rate, sample_days=sample_days,
                information_cost=information_cost, recovery_rate=recovery_rate,
                minimum_cash_reserve=minimum_cash_reserve,
                demand_shock_multiplier=multiplier, demand_shock_day=shock_day,
            )
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"{name} failed: {exc}") from exc
        paired_effects = paired_bootstrap_effects(detail, seed=seed + 991 + index)
        for policy, group in detail.groupby("policy", sort=False):
            output.append({
                "scenario": name,
                "policy": str(policy),
                "mean_terminal_wealth": float(group["terminal_wealth"].mean()),
                "sd_terminal_wealth": float(group["terminal_wealth"].std(ddof=1)),
                "mean_unpaid_holding_cost": float(group["unpaid_holding_cost"].mean()),
                "mean_fill_rate": float(group["fill_rate"].mean()),
                "mean_lost_sales": float(group["lost_sales"].mean()),
                "mean_censored_demand_days": float(group["censored_demand_days"].mean()),
                "mean_information_cost": float(group["information_cost"].mean()),
                "mean_cash_constraint_days": float(group["cash_constraint_days"].mean()),
                "mean_procurement_cost": float(group["procurement_cost"].mean()),
                "paired_effects": paired_effects,
            })
    return {
        "results": output,
        "design": {
            "replications_per_policy_per_scenario": replications,
            "horizon_days": horizon,
            "seed": seed,
            "minimum_cash_reserve": minimum_cash_reserve,
            "paired_random_numbers": True,
            "scenarios": [name for name, *_ in scenarios],
        },
        "limitations": [
            "Demand shock is a known +50% step change at the midpoint; it is a designed stress test, not a forecast.",
            "Liquidity squeeze halves opening cash; it does not model credit lines or supplier renegotiation.",
            "The information policy uses a stationary Gamma-Poisson belief and may be misspecified after a regime shift.",
            "All results are simulated under supplied assumptions, not observed business outcomes.",
        ],
    }



@app.post("/api/supplier-performance")
async def supplier_performance(
    file: UploadFile = File(...),
    supplier_column: str = Form(...),
    order_date_column: str = Form(...),
    promised_date_column: str = Form(...),
    received_date_column: str = Form(...),
    purchase_order_column: str | None = Form(None),
) -> dict[str, Any]:
    """Estimate supplier delivery performance from completed PO records."""
    frame = await read_table(file)
    try:
        result = analyse_supplier_history(
            frame, supplier_column=supplier_column,
            order_date_column=order_date_column,
            promised_date_column=promised_date_column,
            received_date_column=received_date_column,
            purchase_order_column=purchase_order_column or None,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return result


@app.post("/api/portfolio-optimise")
async def portfolio_optimise(
    file: UploadFile = File(...),
    date_column: str = Form(...),
    product_column: str = Form(...),
    quantity_column: str = Form(...),
    opening_cash: float = Form(...),
    assumptions_json: str = Form(...),
) -> dict[str, Any]:
    """Allocate one working-capital pool across multiple products."""
    frame = await read_table(file)
    required = [date_column, product_column, quantity_column]
    _require_distinct_columns(required, "portfolio sales mapping")
    missing = [column for column in required if column not in frame.columns]
    if missing:
        raise HTTPException(status_code=400, detail=f"Missing selected columns: {missing}")
    try:
        assumptions = json.loads(assumptions_json)
        if not isinstance(assumptions, list) or not 1 <= len(assumptions) <= 100:
            raise ValueError("Provide assumptions for 1 to 100 products.")
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid product assumptions: {exc}") from exc
    data = frame.copy()
    data["_date"] = pd.to_datetime(data[date_column], errors="coerce", utc=True).dt.tz_convert(None)
    data["_quantity"] = pd.to_numeric(data[quantity_column], errors="coerce")
    data["_product"] = data[product_column].astype(str)
    data = data.dropna(subset=["_date", "_quantity"])
    data = data[np.isfinite(data["_quantity"].to_numpy(dtype=float))]
    data = data[data["_quantity"] > 0]
    if data.empty:
        raise HTTPException(status_code=400, detail="No positive-quantity sales observations were found.")
    data["_day"] = data["_date"].dt.normalize()
    daily = data.groupby(["_product", "_day"])["_quantity"].sum()
    product_inputs = []
    diagnostics = []
    for assumption in assumptions:
        if not isinstance(assumption, dict) or "product" not in assumption:
            raise HTTPException(status_code=400, detail="Each product assumption needs a product identifier.")
        sku = str(assumption["product"])
        if sku not in daily.index.get_level_values(0):
            diagnostics.append({"product": sku, "status": "excluded", "reason": "No positive sales history"})
            continue
        series = daily.xs(sku, level=0).sort_index()
        calendar = pd.date_range(series.index.min(), series.index.max(), freq="D")
        series = series.reindex(calendar, fill_value=0.0).astype(float)
        if len(series) < 14:
            diagnostics.append({"product": sku, "status": "excluded", "reason": "Fewer than 14 calendar observations"})
            continue
        item = dict(assumption)
        item["daily_mean"] = float(series.mean())
        item["daily_variance"] = float(series.var(ddof=1)) if len(series) > 1 else float(series.mean())
        product_inputs.append(item)
        diagnostics.append({"product": sku, "status": "included", "observations": int(len(series))})
    if not product_inputs:
        raise HTTPException(status_code=400, detail="No selected products had at least 14 calendar days of usable sales history.")
    try:
        result = optimise_portfolio(product_inputs, opening_cash=opening_cash)
        capital_frontier = []
        for multiplier in (0.5, 0.75, 1.0, 1.25, 1.5):
            budget = float(opening_cash * multiplier)
            frontier_run = optimise_portfolio(
                product_inputs, opening_cash=budget, max_total_units=1000
            )
            capital_frontier.append({
                "budget_multiplier": multiplier,
                "opening_cash": budget,
                "cash_allocated": frontier_run["cash_allocated"],
                "cash_remaining": frontier_run["cash_remaining"],
                "units_ordered": frontier_run["units_ordered"],
                "expected_marginal_contribution": frontier_run["portfolio_expected_marginal_contribution"],
                "products_receiving_orders": sum(
                    1 for row in frontier_run["allocation"] if row["recommended_order"] > 0
                ),
            })
        supplier_sensitivity = []
        for reliability_multiplier in (1.0, 0.8, 0.6):
            scenario_products = [
                {**item, "supplier_reliability": min(
                    1.0, max(0.0, float(item.get("supplier_reliability", 1.0)) * reliability_multiplier
                ))}
                for item in product_inputs
            ]
            scenario = optimise_portfolio(
                scenario_products, opening_cash=opening_cash, max_total_units=1000
            )
            risk_values = [
                row["estimated_lead_time_stockout_probability"]
                for row in scenario["allocation"]
            ]
            supplier_sensitivity.append({
                "reliability_multiplier": reliability_multiplier,
                "scenario": ("Entered assumptions" if reliability_multiplier == 1.0
                             else f"{int((1 - reliability_multiplier) * 100)}% relative reliability reduction"),
                "cash_allocated": scenario["cash_allocated"],
                "cash_remaining": scenario["cash_remaining"],
                "units_ordered": scenario["units_ordered"],
                "expected_marginal_contribution": scenario["portfolio_expected_marginal_contribution"],
                "mean_product_stockout_probability": float(np.mean(risk_values)) if risk_values else 0.0,
            })
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Portfolio allocation failed: {exc}") from exc
    result["capital_frontier"] = capital_frontier
    result["supplier_sensitivity"] = supplier_sensitivity
    result["supplier_sensitivity_note"] = "Reliability stress scenarios multiply each entered supplier reliability by 1.0, 0.8 and 0.6. They are deterministic assumption shocks, not probability forecasts."
    result["inventory_pipeline_note"] = (
        "Lead-time stockout risk now accounts for a single full inbound receipt from its entered due day "
        "and checks cumulative demand before and after receipt across on-time and delayed supplier scenarios. "
        "A receipt on or after the end of a scenario's protection window cannot reduce risk inside that window. "
        "The newly recommended order is excluded from this risk because it arrives only after its own lead time. "
        "Partial receipts, cancellations and quality holds are not modelled. The greedy contribution allocator "
        "still uses an aggregate lead-time approximation rather than a full daily receipt-and-sales simulation."
    )
    result["capital_frontier_note"] = "Five budget scenarios; each frontier point uses the same allocation heuristic with a 1,000-unit search cap for comparable runtime."
    result["data_diagnostics"] = diagnostics
    result["supplier_assumptions"] = {
        "fields": ["supplier_reliability", "delay_days", "moq", "capacity"],
        "source": "User-entered assumptions; not inferred from sales history.",
        "reliability_interpretation": "Probability an order arrives on the stated lead-time day; otherwise the configured delay is added.",
    }
    result["data_design"] = {
        "demand_estimator": "Mean and sample variance of daily aggregated positive sales, with zero-sale calendar days filled in.",
        "products_included": len(product_inputs),
        "historical_observations_are_not_stockout_adjusted": True,
    }
    return result


@app.post("/api/research-package")
def research_package(ledger_json: str = Form(...)):
    """Package a browser experiment ledger with summaries, replications and integrity hashes."""
    if len(ledger_json.encode("utf-8")) > 8 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Experiment ledger exceeds the 8 MB package limit.")
    try:
        ledger = json.loads(ledger_json)
    except Exception as exc:
        raise HTTPException(status_code=400, detail="ledger_json must contain valid JSON.") from exc
    if not isinstance(ledger, list) or len(ledger) > 100:
        raise HTTPException(status_code=400, detail="Provide a JSON array containing no more than 100 experiment records.")
    if not all(isinstance(item, dict) for item in ledger):
        raise HTTPException(status_code=400, detail="Every experiment record must be a JSON object.")

    replication_rows = []
    daily_series_rows = []
    forecast_prediction_rows = []
    summary_rows = []
    for index, item in enumerate(ledger, start=1):
        summary_rows.append({
            "experiment_id": index,
            "kind": item.get("kind", ""),
            "timestamp": item.get("timestamp", ""),
            "configuration_json": json.dumps(item.get("configuration", {}), sort_keys=True, default=str),
            "result_json": json.dumps(item.get("result", {}), sort_keys=True, default=str),
            "reproducibility_json": json.dumps(item.get("reproducibility", {}), sort_keys=True, default=str),
        })

        def collect(value, path=""):
            if isinstance(value, dict):
                for key, child in value.items():
                    child_path = f"{path}.{key}" if path else key
                    if key in {"replication_results", "daily_series", "forecast_predictions"} and isinstance(child, list):
                        destination = {"replication_results": replication_rows, "daily_series": daily_series_rows, "forecast_predictions": forecast_prediction_rows}[key]
                        for row in child:
                            if isinstance(row, dict):
                                destination.append({
                                    "experiment_id": index,
                                    "experiment_kind": item.get("kind", ""),
                                    "experiment_timestamp": item.get("timestamp", ""),
                                    "result_path": child_path,
                                    **{k: (json.dumps(v, sort_keys=True, default=str) if isinstance(v, (dict, list)) else v)
                                       for k, v in row.items()},
                                })
                    else:
                        collect(child, child_path)
            elif isinstance(value, list):
                for child_index, child in enumerate(value):
                    collect(child, f"{path}[{child_index}]")

        collect(item)

    paired_rows = []
    pair_groups = {}
    for row in replication_rows:
        if "replication" not in row or "policy" not in row:
            continue
        key = (row["experiment_id"], row["result_path"], row["replication"])
        pair_groups.setdefault(key, {})[row["policy"]] = row
    for (experiment_id, result_path, replication), policies in pair_groups.items():
        enabled = policies.get("Information enabled")
        control = policies.get("No paid information")
        if enabled is None or control is None:
            continue
        paired = {
            "experiment_id": experiment_id,
            "result_path": result_path,
            "replication": replication,
        }
        for metric, value in enabled.items():
            control_value = control.get(metric)
            if metric in {"experiment_id", "experiment_kind", "experiment_timestamp",
                          "result_path", "replication", "policy"}:
                continue
            if isinstance(value, (int, float)) and not isinstance(value, bool) and isinstance(control_value, (int, float)) and not isinstance(control_value, bool):
                paired[f"{metric}_difference_enabled_minus_control"] = value - control_value
        paired_rows.append(paired)

    def make_csv(rows):
        output = io.StringIO(newline="")
        if not rows:
            output.write("no_rows\n")
        else:
            columns = list(dict.fromkeys(key for row in rows for key in row))
            writer = csv.DictWriter(output, fieldnames=columns, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows)
        return output.getvalue().encode("utf-8")

    files = {
        "experiment_ledger.json": json.dumps(ledger, indent=2, sort_keys=True, default=str).encode("utf-8"),
        "experiment_index.csv": make_csv(summary_rows),
        "replication_results.csv": make_csv(replication_rows),
        "calibrated_daily_series.csv": make_csv(daily_series_rows),
        "forecast_predictions.csv": make_csv(forecast_prediction_rows),
        "paired_policy_differences.csv": make_csv(paired_rows),
        "README.txt": (
            "INVENTRA RESEARCH PACKAGE\n"
            "========================\n\n"
            "Contents: original browser experiment ledger, experiment index, replication-level rows, and paired differences (information enabled minus no paid information).\n"
            "The package preserves recorded configurations and results; it does not independently validate model assumptions.\n"
            "Simulated outputs are conditional on the stated simulator and are not observed business outcomes or causal estimates.\n"
            "Some experiment types may store aggregate results without replication-level rows.\n"
            "Keep this package with the source-code commit, dataset version, and analysis notes used for the study.\n"
        ).encode("utf-8"),
    }
    manifest = {
        "package_format": "INVENTRA-research-package-v1",
        "source_commit": os.getenv("VERCEL_GIT_COMMIT_SHA") or os.getenv("GIT_COMMIT_SHA") or "not-available",
        "source_ref": os.getenv("VERCEL_GIT_COMMIT_REF") or os.getenv("GIT_BRANCH") or "not-available",
        "experiment_count": len(ledger),
        "replication_row_count": len(replication_rows),
        "daily_series_row_count": len(daily_series_rows),
        "forecast_prediction_row_count": len(forecast_prediction_rows),
        "paired_policy_difference_row_count": len(paired_rows),
        "files": {name: {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
                  for name, data in files.items()},
    }
    files["manifest.json"] = json.dumps(manifest, indent=2, sort_keys=True).encode("utf-8")
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as bundle:
        for name, data in files.items():
            bundle.writestr(name, data)
    archive.seek(0)
    return StreamingResponse(
        archive,
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="inventra-research-package.zip"'},
    )


@app.post("/api/demand-calibration")
async def demand_calibration(
    file: UploadFile = File(...),
    date_column: str = Form(...),
    demand_column: str = Form(...),
    sku_column: str = Form(""),
    sku_value: str = Form(""),
    train_fraction: float = Form(0.80),
) -> dict[str, Any]:
    """Create an exploratory daily-demand profile and Gamma-Poisson moment match."""
    if not np.isfinite(train_fraction) or not 0.60 <= train_fraction <= 0.90:
        raise HTTPException(status_code=400, detail="Chronological training fraction must be between 0.60 and 0.90.")
    frame = await read_table(file)
    required = [date_column, demand_column]
    if sku_value and not sku_column:
        raise HTTPException(status_code=400, detail="Choose a SKU column when filtering by SKU value.")
    if sku_column:
        required.append(sku_column)
    _require_distinct_columns(required, "calibration")
    missing = [column for column in required if column not in frame.columns]
    if missing:
        raise HTTPException(status_code=400, detail=f"Column(s) not found: {', '.join(missing)}.")
    if sku_value:
        frame = frame.loc[frame[sku_column].astype(str) == sku_value].copy()
    if frame.empty:
        raise HTTPException(status_code=400, detail="No rows remain after applying the SKU filter.")

    dates = pd.to_datetime(frame[date_column], errors="coerce", utc=True).dt.tz_convert(None).dt.normalize()
    demand = pd.to_numeric(frame[demand_column], errors="coerce")
    valid = dates.notna() & demand.notna() & np.isfinite(demand)
    invalid_rows = int((~valid).sum())
    negative_rows = int((valid & (demand < 0)).sum())
    valid &= demand >= 0
    clean = pd.DataFrame({"date": dates[valid], "demand": demand[valid].astype(float)})
    if clean.empty:
        raise HTTPException(status_code=400, detail="No valid non-negative demand observations remain.")
    daily = clean.groupby("date")["demand"].sum().sort_index()
    calendar = pd.date_range(daily.index.min(), daily.index.max(), freq="D")
    if len(calendar) < 10:
        raise HTTPException(status_code=400, detail="At least 10 calendar days are required for a chronological calibration split.")
    if len(calendar) > 3650:
        raise HTTPException(status_code=400, detail="Calibration range exceeds 10 years; filter the input to a shorter period.")
    daily = daily.reindex(calendar, fill_value=0.0).astype(float)
    split = int(np.floor(len(daily) * train_fraction))
    split = min(max(split, 2), len(daily) - 1)
    train = daily.iloc[:split]
    test = daily.iloc[split:]

    def describe(values: pd.Series) -> dict[str, Any]:
        array = values.to_numpy(dtype=float)
        mean = float(np.mean(array))
        variance = float(np.var(array, ddof=1)) if len(array) > 1 else 0.0
        standard_deviation = float(np.std(array, ddof=1)) if len(array) > 1 else 0.0
        autocorrelation = None
        if len(array) > 2 and standard_deviation > 0:
            autocorrelation = float(pd.Series(array).autocorr(lag=1))
            if not np.isfinite(autocorrelation):
                autocorrelation = None
        trend_slope = float(np.polyfit(np.arange(len(array)), array, 1)[0]) if len(array) > 1 else 0.0
        return {
            "days": int(len(array)),
            "mean_daily_demand": mean,
            "median_daily_demand": float(np.median(array)),
            "variance_daily_demand": variance,
            "standard_deviation": standard_deviation,
            "coefficient_of_variation": float(standard_deviation / mean) if mean > 0 else None,
            "zero_demand_share": float(np.mean(array == 0)),
            "poisson_dispersion_ratio": float(variance / mean) if mean > 0 else None,
            "lag_1_autocorrelation": autocorrelation,
            "linear_trend_units_per_day": trend_slope,
        }

    train_stats = describe(train)
    test_stats = describe(test)
    weekday_means = train.groupby(train.index.day_of_week).mean().reindex(range(7), fill_value=0.0)
    weekday_names = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    weekday_profile = {weekday_names[index]: float(weekday_means.iloc[index]) for index in range(7)}
    positive_weekday_means = [value for value in weekday_profile.values() if value > 0]
    train_stats["weekly_seasonality_ratio"] = (
        float(max(positive_weekday_means) / min(positive_weekday_means))
        if len(positive_weekday_means) == 7 else None
    )
    weekday_mean = float(weekday_means.iloc[:5].mean())
    weekend_mean = float(weekday_means.iloc[5:].mean())
    train_stats["weekend_to_weekday_mean_ratio"] = weekend_mean / weekday_mean if weekday_mean > 0 else None
    mean, variance = train_stats["mean_daily_demand"], train_stats["variance_daily_demand"]
    gamma_shape = gamma_rate = None
    if mean > 0 and variance > mean:
        gamma_shape = float((mean * mean) / (variance - mean))
        gamma_rate = float(gamma_shape / mean)
    daily_rows = [
        {"date": date.strftime("%Y-%m-%d"), "day_of_week": date.day_name(), "demand": float(value),
         "period": "train" if index < split else "test"}
        for index, (date, value) in enumerate(daily.items())
    ]
    forecast_metrics, forecast_predictions = rolling_origin_backtest(
        daily.to_numpy(dtype=float), initial_window=split, step=1
    )
    prediction_rows = json.loads(forecast_predictions.to_json(orient="records"))
    for row in prediction_rows:
        origin = int(row["Origin"])
        row["Date"] = daily.index[origin].strftime("%Y-%m-%d")
    return {
        "selected_sku": sku_value or None,
        "date_column": date_column,
        "demand_column": demand_column,
        "sku_column": sku_column or None,
        "rows_after_sku_filter": int(len(frame)),
        "transaction_rows_used": int(len(clean)),
        "invalid_rows_excluded": invalid_rows,
        "negative_rows_excluded": negative_rows,
        "calendar_days": int(len(daily)),
        "date_start": daily.index.min().strftime("%Y-%m-%d"),
        "date_end": daily.index.max().strftime("%Y-%m-%d"),
        "train_fraction": float(train_fraction),
        "train_end": train.index.max().strftime("%Y-%m-%d"),
        "test_start": test.index.min().strftime("%Y-%m-%d"),
        "training": train_stats,
        "test": test_stats,
        "full_series": describe(daily),
        "training_day_of_week_mean": weekday_profile,
        "forecast_metrics": json.loads(forecast_metrics.to_json(orient="records")),
        "forecast_predictions": prediction_rows,
        "gamma_poisson_moment_match": {
            "prior_shape": gamma_shape,
            "prior_rate": gamma_rate,
            "identified": gamma_shape is not None,
            "method": "Method-of-moments match to marginal daily mean and variance on the training segment; exploratory only.",
        },
        "daily_series": daily_rows,
        "limitations": [
            "Sales are not necessarily unconstrained demand: stockouts and lost sales are not observed in ordinary transaction exports.",
            "The Gamma-Poisson moment match assumes exchangeable daily observations and can be distorted by trend, seasonality, autocorrelation and promotions.",
            "This endpoint does not estimate inventory, lead time, procurement cost, holding cost or cash constraints.",
            "The chronological test segment is reported separately and is not used to estimate the training prior.",
        ],
    }
