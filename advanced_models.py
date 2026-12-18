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
    "Seasonal naive (7-day)",
    "Seasonal average (4-week)",
    "Exponential smoothing",
    "Croston SBA",
    "TSB intermittent",
    "Holt linear trend",
]


def forecast_demand(history, method: str, *, alpha: float = 0.2, beta: float = 0.1) -> float:
    """Return a non-negative one-step point forecast."""
    if method not in FORECAST_METHODS:
        raise ValueError(f"Unknown forecasting method: {method}")
    if (isinstance(alpha, (bool, np.bool_)) or isinstance(beta, (bool, np.bool_))
            or not np.isfinite(alpha) or not 0 < alpha <= 1
            or not np.isfinite(beta) or not 0 < beta <= 1):
        raise ValueError("Smoothing parameters alpha and beta must be finite and in (0, 1].")
    x = np.asarray(list(history), dtype=float)
    if x.size == 0:
        return 0.0
    if x.ndim != 1 or not np.all(np.isfinite(x)) or np.any(x < 0):
        raise ValueError("History must be one-dimensional finite, non-negative demand.")

    if method == "Historical average":
        value = float(np.mean(x))
    elif method == "7-day moving average":
        value = float(np.mean(x[-7:]))
    elif method == "Seasonal naive (7-day)":
        value = float(x[-7]) if len(x) >= 7 else float(np.mean(x))
    elif method == "Seasonal average (4-week)":
        if len(x) >= 28:
            value = float(np.mean([x[-7], x[-14], x[-21], x[-28]]))
        elif len(x) >= 7:
            value = float(np.mean(x[-7:]))
        else:
            value = float(np.mean(x))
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
        # Initialise occurrence from the first observation, then update only
        # with subsequent observations. Initialising from the full-sample
        # frequency and replaying the full history double-counts the data.
        first_positive = np.flatnonzero(x > 0)
        if len(first_positive) == 0:
            return 0.0
        first = int(first_positive[0])
        occurrence = float(x[0] > 0)
        size = float(x[first])
        for idx in range(1, len(x)):
            obs = float(x[idx])
            occurrence = beta * float(obs > 0) + (1 - beta) * occurrence
            if obs > 0 and idx != first:
                size = alpha * obs + (1 - alpha) * size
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
    if (isinstance(initial_window, (bool, np.bool_))
            or not np.isfinite(initial_window)
            or int(initial_window) != initial_window
            or initial_window < 2):
        raise ValueError("Initial training window must be a finite whole number of at least two.")
    if (isinstance(step, (bool, np.bool_))
            or not np.isfinite(step)
            or int(step) != step
            or step < 1):
        raise ValueError("Backtest step must be a finite positive whole number.")
    if values.ndim != 1 or len(values) <= initial_window:
        raise ValueError("Series must be one-dimensional and longer than the initial training window.")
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
    for column in ("Lower 80", "Upper 80", "Lower 95", "Upper 95"):
        predictions[column] = np.nan
    # Prequential residual intervals use only forecast errors from earlier origins.
    # A minimum calibration history avoids presenting unstable bands as precise.
    for method, indices in predictions.groupby("Method", sort=False).groups.items():
        ordered = sorted(indices, key=lambda idx: predictions.at[idx, "Origin"])
        prior_errors: list[float] = []
        for idx in ordered:
            forecast = float(predictions.at[idx, "Forecast"])
            if len(prior_errors) >= 5:
                lower80, upper80 = np.quantile(prior_errors, [0.10, 0.90])
                lower95, upper95 = np.quantile(prior_errors, [0.025, 0.975])
                predictions.at[idx, "Lower 80"] = max(0.0, forecast + float(lower80))
                predictions.at[idx, "Upper 80"] = max(0.0, forecast + float(upper80))
                predictions.at[idx, "Lower 95"] = max(0.0, forecast + float(lower95))
                predictions.at[idx, "Upper 95"] = max(0.0, forecast + float(upper95))
            else:
                for column in ("Lower 80", "Upper 80", "Lower 95", "Upper 95"):
                    predictions.at[idx, column] = np.nan
            prior_errors.append(float(predictions.at[idx, "Actual"]) - forecast)
    scores = []
    for method, frame in predictions.groupby("Method", sort=False):
        errors = frame["Actual"].to_numpy() - frame["Forecast"].to_numpy()
        scale = float(np.mean(np.abs(np.diff(values[:initial_window])))) if initial_window > 1 else 0.0
        residual_acf1 = (
            float(np.corrcoef(errors[:-1], errors[1:])[0, 1])
            if len(errors) >= 3 and np.std(errors[:-1]) > 0 and np.std(errors[1:]) > 0
            else np.nan
        )
        scores.append({
            "Method": method,
            "Origins": len(frame),
            "MAE": float(np.mean(np.abs(errors))),
            "Median AE": float(np.median(np.abs(errors))),
            "RMSE": float(np.sqrt(np.mean(errors ** 2))),
            "Residual ACF(1)": residual_acf1,
            "Bias (forecast - actual)": float(np.mean(frame["Forecast"].to_numpy() - frame["Actual"].to_numpy())),
            "WAPE (%)": float(100 * np.sum(np.abs(errors)) / max(np.sum(np.abs(frame["Actual"])), 1.0)),
            "MASE": float(np.mean(np.abs(errors)) / scale) if scale > 0 else np.nan,
            "80% interval coverage (%)": float(100 * ((frame.loc[frame["Lower 80"].notna(), "Actual"] >= frame.loc[frame["Lower 80"].notna(), "Lower 80"]) & (frame.loc[frame["Lower 80"].notna(), "Actual"] <= frame.loc[frame["Lower 80"].notna(), "Upper 80"])).mean()) if frame["Lower 80"].notna().any() else np.nan,
            "95% interval coverage (%)": float(100 * ((frame.loc[frame["Lower 95"].notna(), "Actual"] >= frame.loc[frame["Lower 95"].notna(), "Lower 95"]) & (frame.loc[frame["Lower 95"].notna(), "Actual"] <= frame.loc[frame["Lower 95"].notna(), "Upper 95"])).mean()) if frame["Lower 95"].notna().any() else np.nan,
            "Interval origins": int(frame["Lower 80"].notna().sum()),
            "Mean 80% interval width": float((frame.loc[frame["Lower 80"].notna(), "Upper 80"] - frame.loc[frame["Lower 80"].notna(), "Lower 80"]).mean()) if frame["Lower 80"].notna().any() else np.nan,
        })
    return pd.DataFrame(scores).sort_values("MAE").reset_index(drop=True), predictions


def detect_demand_shifts(series, *, window: int = 14, threshold: float = 2.0) -> pd.DataFrame:
    """Flag rolling-mean deviations from a fixed, strictly historical baseline.

    The first window observations establish the baseline. A shift is not
    evaluated until a complete, non-overlapping post-baseline window exists.
    This prevents early observations from being scored against a baseline that
    contains future demand. The detector is descriptive, not causal, and its
    fixed baseline is not designed to adapt to gradual drift.
    """
    raw_values = np.asarray(series, dtype=float)
    if raw_values.ndim != 1 or not np.all(np.isfinite(raw_values)) or np.any(raw_values < 0):
        raise ValueError("Demand series must be one-dimensional, finite and non-negative.")
    if (isinstance(window, (bool, np.bool_))
            or not np.isfinite(window)
            or int(window) != window
            or window < 2):
        raise ValueError("Shift-detection window must be a finite whole number of at least two.")
    if not np.isfinite(threshold) or threshold <= 0:
        raise ValueError("Shift threshold must be positive and finite.")
    values = pd.Series(raw_values)
    if len(values) < window * 2:
        raise ValueError("At least two rolling windows are required.")

    baseline = values.iloc[:window]
    mean = float(baseline.mean())
    sd = float(baseline.std(ddof=1))
    rolling = values.rolling(window, min_periods=window).mean()
    # Only evaluate a full rolling window that begins after the baseline.
    first_evaluable = 2 * int(window) - 1
    z = (rolling - mean) / max(sd / np.sqrt(window), 1e-9)
    evaluable = pd.Series(np.arange(len(values)) >= first_evaluable, index=values.index)
    z = z.where(evaluable)
    return pd.DataFrame({
        "Observation": np.arange(len(values)),
        "Actual demand": values,
        f"{window}-day rolling mean": rolling,
        "Baseline mean": mean,
        "Standardised deviation": z,
        "Shift flag": (z.abs() >= threshold).fillna(False),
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
    if (isinstance(lead_protection_days, (bool, np.bool_))
            or not np.isfinite(lead_protection_days)
            or int(lead_protection_days) != lead_protection_days
            or lead_protection_days < 1):
        raise ValueError("Lead protection period must be a finite positive whole number of days.")
    if isinstance(service_level, (bool, np.bool_)) or not np.isfinite(service_level) or not 0 < service_level < 1:
        raise ValueError("Service level must be finite and between 0 and 1.")
    if (isinstance(prior_shape, (bool, np.bool_)) or isinstance(prior_rate, (bool, np.bool_))
            or not np.isfinite(prior_shape) or prior_shape <= 0
            or not np.isfinite(prior_rate) or prior_rate <= 0):
        raise ValueError("Gamma prior parameters must be finite and positive.")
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


def value_of_information_gamma_poisson(*, prior_shape=1.0, prior_rate=1.0,
                                      sample_days=7, protection_days=4,
                                      underage_cost=5.0, overage_cost=1.0,
                                      information_cost=0.0, simulations=5000,
                                      seed=42):
    """Monte Carlo Bayesian value of a demand-information sample.

    A latent Poisson demand rate has a Gamma prior. An optional sample of
    sample_days observations updates the posterior before the replenishment
    decision. Baseline and informed newsvendor decisions are evaluated on
    common simulated latent rates and future demand.
    """
    if (isinstance(prior_shape, (bool, np.bool_)) or isinstance(prior_rate, (bool, np.bool_))
            or not np.isfinite(prior_shape) or prior_shape <= 0
            or not np.isfinite(prior_rate) or prior_rate <= 0):
        raise ValueError("Gamma prior parameters must be finite and positive.")
    integer_inputs = (
        ("Sample days", sample_days, 1),
        ("Protection days", protection_days, 1),
        ("Simulation count", simulations, 100),
    )
    for label, value, minimum in integer_inputs:
        if (isinstance(value, (bool, np.bool_))
                or not np.isfinite(value)
                or int(value) != value
                or value < minimum):
            raise ValueError(f"{label} must be a finite whole number of at least {minimum}.")
    if (any(isinstance(value, (bool, np.bool_)) for value in
            (underage_cost, overage_cost, information_cost))
            or not np.isfinite(underage_cost) or underage_cost <= 0
            or not np.isfinite(overage_cost) or overage_cost <= 0
            or not np.isfinite(information_cost) or information_cost < 0):
        raise ValueError("Underage and overage costs must be finite and positive; information cost must be finite and non-negative.")
    if (isinstance(seed, (bool, np.bool_))
            or not isinstance(seed, (int, np.integer))
            or seed < 0):
        raise ValueError("Seed must be a non-negative whole number.")

    fractile = underage_cost / (underage_cost + overage_cost)
    baseline_p = prior_rate / (prior_rate + protection_days)
    baseline_q = int(nbinom.ppf(fractile, prior_shape, baseline_p))

    rng = np.random.default_rng(seed)
    latent = rng.gamma(prior_shape, 1.0 / prior_rate, simulations)
    signal = rng.poisson(latent * sample_days)
    actual = rng.poisson(latent * protection_days)

    post_shape = prior_shape + signal
    post_rate = prior_rate + sample_days
    post_p = post_rate / (post_rate + protection_days)
    informed_q = nbinom.ppf(fractile, post_shape, post_p).astype(int)

    def loss(q):
        return underage_cost * np.maximum(actual - q, 0) + overage_cost * np.maximum(q - actual, 0)

    base_loss = float(np.mean(loss(baseline_q)))
    informed_loss = float(np.mean(loss(informed_q)))
    gross = base_loss - informed_loss
    net = gross - information_cost
    return {
        "baseline_order_quantity": baseline_q,
        "mean_informed_order_quantity": float(np.mean(informed_q)),
        "baseline_expected_loss": base_loss,
        "informed_expected_loss": informed_loss,
        "gross_value_of_information": float(gross),
        "information_cost": float(information_cost),
        "net_value_of_information": float(net),
        "acquire_information": bool(net > 0),
        "simulations": int(simulations),
        "critical_fractile": float(fractile),
    }
