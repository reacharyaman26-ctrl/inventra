"""Advanced research models used by the INVENTRA workbench.

These are transparent baseline implementations, not claims of universal
forecast superiority. All stochastic assumptions are exposed in the UI.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.stats import nbinom


FORECAST_METHODS = [
    "Historical average",
    "7-day moving average",
    "Exponential smoothing",
    "Croston SBA",
    "TSB intermittent",
    "Holt linear trend",
]


def forecast_demand(history, method: str, *, alpha: float = 0.2, beta: float = 0.1) -> float:
    """Return a non-negative one-step point forecast."""
    x = np.asarray(list(history), dtype=float)
    if x.size == 0:
        return 0.0
    if not np.all(np.isfinite(x)) or np.any(x < 0):
        raise ValueError("History must contain finite, non-negative demand.")

    if method == "Historical average":
        value = float(np.mean(x))
    elif method == "7-day moving average":
        value = float(np.mean(x[-7:]))
    elif method == "Exponential smoothing":
        level = float(x[0])
        for obs in x[1:]:
            level = alpha * float(obs) + (1 - alpha) * level
        value = level
    elif method == "Croston SBA":
        nonzero = np.flatnonzero(x > 0)
        if len(nonzero) == 0:
            return 0.0
        first = int(nonzero[0])
        z = float(x[first])
        interval = float(first + 1)
        last = first
        for idx in nonzero[1:]:
            z = alpha * float(x[idx]) + (1 - alpha) * z
            interval_obs = float(idx - last)
            interval = alpha * interval_obs + (1 - alpha) * interval
            last = int(idx)
        value = (1 - alpha / 2) * z / max(interval, 1e-9)
    elif method == "TSB intermittent":
        occurrence = float(np.mean(x > 0))
        positives = x[x > 0]
        size = float(positives[0]) if len(positives) else 0.0
        for obs in x:
            occurrence = beta * float(obs > 0) + (1 - beta) * occurrence
            if obs > 0:
                size = alpha * float(obs) + (1 - alpha) * size
        value = occurrence * size
    elif method == "Holt linear trend":
        if len(x) < 2:
            value = float(x[-1])
        else:
            level = float(x[0])
            trend = float(x[1] - x[0])
            for obs in x[1:]:
                previous = level
                level = alpha * float(obs) + (1 - alpha) * (level + trend)
                trend = beta * (level - previous) + (1 - beta) * trend
            value = level + trend
    else:
        raise ValueError(f"Unknown forecasting method: {method}")
    return float(max(0.0, value))


def rolling_origin_backtest(series, *, initial_window: int = 30, step: int = 1) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Expanding-window, one-step-ahead evaluation with no future leakage."""
    values = np.asarray(series, dtype=float)
    if values.ndim != 1 or len(values) <= initial_window:
        raise ValueError("Series must be longer than the initial training window.")
    if not np.all(np.isfinite(values)) or np.any(values < 0):
        raise ValueError("Series must contain finite, non-negative demand.")
    methods = FORECAST_METHODS
    rows = []
    for origin in range(initial_window, len(values), step):
        history = values[:origin]
        actual = float(values[origin])
        for method in methods:
            rows.append({
                "Origin": origin,
                "Method": method,
                "Actual": actual,
                "Forecast": forecast_demand(history, method),
                "Training observations": origin,
            })
    predictions = pd.DataFrame(rows)
    scores = []
    for method, frame in predictions.groupby("Method", sort=False):
        errors = frame["Actual"].to_numpy() - frame["Forecast"].to_numpy()
        scale = float(np.mean(np.abs(np.diff(values[:initial_window])))) if initial_window > 1 else 0.0
        scores.append({
            "Method": method,
            "Origins": len(frame),
            "MAE": float(np.mean(np.abs(errors))),
            "RMSE": float(np.sqrt(np.mean(errors ** 2))),
            "WAPE (%)": float(100 * np.sum(np.abs(errors)) / max(np.sum(np.abs(frame["Actual"])), 1.0)),
            "MASE": float(np.mean(np.abs(errors)) / scale) if scale > 0 else np.nan,
        })
    return pd.DataFrame(scores).sort_values("MAE").reset_index(drop=True), predictions


def detect_demand_shifts(series, *, window: int = 14, threshold: float = 2.0) -> pd.DataFrame:
    """Flag rolling-mean deviations from an initial baseline; descriptive, not causal."""
    values = pd.Series(np.asarray(series, dtype=float))
    if len(values) < window * 2:
        raise ValueError("At least two rolling windows are required.")
    baseline = values.iloc[:window * 2]
    mean = float(baseline.mean())
    sd = float(baseline.std(ddof=1))
    rolling = values.rolling(window, min_periods=window).mean()
    z = (rolling - mean) / max(sd / np.sqrt(window), 1e-9)
    return pd.DataFrame({
        "Observation": np.arange(len(values)),
        "Actual demand": values,
        f"{window}-day rolling mean": rolling,
        "Baseline mean": mean,
        "Standardised deviation": z,
        "Shift flag": z.abs() >= threshold,
    })


def bayesian_poisson_reorder_point(history, *, lead_protection_days: int, service_level: float,
                                   prior_shape: float = 1.0, prior_rate: float = 1.0) -> dict:
    """Gamma-Poisson posterior predictive quantile for aggregate lead-period demand.

    Assumes conditionally iid Poisson daily demand with an unknown constant rate.
    The posterior predictive is negative-binomial. It does not model trend,
    serial dependence, or a changing demand regime.
    """
    x = np.asarray(list(history), dtype=float)
    if x.size == 0 or not np.all(np.isfinite(x)) or np.any(x < 0):
        raise ValueError("History must contain finite, non-negative observations.")
    if lead_protection_days < 1:
        raise ValueError("Lead protection period must be at least one day.")
    if not 0 < service_level < 1:
        raise ValueError("Service level must be between 0 and 1.")
    if prior_shape <= 0 or prior_rate <= 0:
        raise ValueError("Gamma prior parameters must be positive.")
    if not np.allclose(x, np.round(x)):
        raise ValueError("Gamma-Poisson count model requires integer daily demand.")

    shape = float(prior_shape + x.sum())
    rate = float(prior_rate + len(x))
    horizon = int(lead_protection_days)
    # Gamma(shape, rate) mixed with Poisson(horizon * lambda).
    probability = rate / (rate + horizon)
    quantile = int(nbinom.ppf(service_level, shape, probability))
    posterior_mean_daily = shape / rate
    predictive_mean = horizon * posterior_mean_daily
    predictive_variance = horizon * posterior_mean_daily + (horizon ** 2) * shape / (rate ** 2)
    return {
        "posterior_shape": shape,
        "posterior_rate": rate,
        "posterior_mean_daily": posterior_mean_daily,
        "predictive_mean": predictive_mean,
        "predictive_sd": float(np.sqrt(predictive_variance)),
        "reorder_point": quantile,
        "service_level": service_level,
        "lead_protection_days": horizon,
    }
