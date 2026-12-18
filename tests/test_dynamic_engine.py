import pytest
import numpy as np
import pandas as pd

from dynamic_engine import compare_information_policies, simulate_dynamic_episode


def test_dynamic_episode_respects_cash_and_reports_accounting():
    result = simulate_dynamic_episode(
        seed=11, horizon=25, opening_cash=300, opening_inventory=5,
        unit_cost=4, selling_price=8, lead_time=2, information_cost=2,
    )
    assert result.terminal_wealth >= 0
    assert result.ending_cash >= -1e-8
    assert result.fill_rate >= 0
    assert result.lost_sales >= 0
    assert result.information_cost >= 0
    assert result.information_days >= 0


def test_information_policy_comparison_is_paired_and_reproducible():
    detail, summary = compare_information_policies(
        replications=3, seed=20, horizon=12, opening_cash=200,
        unit_cost=2, selling_price=5, lead_time=1, information_cost=1,
    )
    assert len(detail) == 6
    assert set(detail["policy"]) == {"No paid information", "Information enabled"}
    assert len(summary) == 2
    assert (detail.groupby("replication")["terminal_wealth"].size() == 2).all()
    # Common random numbers ensure both policies face identical latent demand paths.
    assert (detail.groupby("replication")["total_demand"].nunique() == 1).all()


def test_invalid_dynamic_inputs_are_rejected():
    with pytest.raises(ValueError):
        simulate_dynamic_episode(horizon=1)
    with pytest.raises(ValueError):
        simulate_dynamic_episode(lead_time=-1)
    with pytest.raises(ValueError):
        simulate_dynamic_episode(service_level=1.0)



def test_demand_regime_shift_increases_exposure_under_same_random_seed():
    baseline = simulate_dynamic_episode(
        seed=91, horizon=80, opening_cash=1000, unit_cost=3,
        selling_price=7, lead_time=2, acquire_information=False,
    )
    shocked = simulate_dynamic_episode(
        seed=91, horizon=80, opening_cash=1000, unit_cost=3,
        selling_price=7, lead_time=2, acquire_information=False,
        demand_shock_multiplier=2.0, demand_shock_day=40,
    )
    assert shocked.total_demand > baseline.total_demand
    assert shocked.lost_sales >= 0


def test_invalid_demand_shock_is_rejected():
    with pytest.raises(ValueError):
        simulate_dynamic_episode(demand_shock_multiplier=0)
    with pytest.raises(ValueError):
        simulate_dynamic_episode(horizon=10, demand_shock_day=10)



def test_paired_bootstrap_effects_preserve_replication_pairs():
    from dynamic_engine import paired_bootstrap_effects
    detail, _ = compare_information_policies(
        replications=8, seed=77, horizon=12, opening_cash=500,
        unit_cost=2, selling_price=5, lead_time=1, information_cost=1,
    )
    effects = paired_bootstrap_effects(detail, metrics=["terminal_wealth"], seed=9, bootstrap_samples=300)
    assert len(effects) == 1
    effect = effects[0]
    assert effect["metric"] == "terminal_wealth"
    assert effect["replications"] == 8
    assert effect["ci_95_low"] <= effect["ci_95_high"]



def test_dynamic_api_returns_replication_rows_and_reproducibility_metadata():
    from backend.main import dynamic_experiment

    result = dynamic_experiment(
        replications=3, seed=123, horizon=8, opening_cash=500,
        opening_inventory=0, unit_cost=2, selling_price=5,
        holding_cost=0.01, lead_time=1, service_level=0.9,
        prior_shape=4, prior_rate=1, sample_days=2,
        information_cost=1, recovery_rate=0.75, minimum_cash_reserve=0,
    )
    rows = result["replication_results"]
    assert len(rows) == 6
    assert {row["policy"] for row in rows} == {
        "No paid information", "Information enabled"
    }
    assert {row["replication"] for row in rows} == {0, 1, 2}
    assert result["reproducibility"]["bootstrap_samples"] == 2000
    assert result["reproducibility"]["bootstrap_seed"] == 1114
    assert result["reproducibility"]["pairing_unit"] == "replication"
    assert result["configuration"]["minimum_cash_reserve"] == 0
    assert len(result["paired_effects"]) >= 1
    assert "censored_demand_days_mean" in result["policy_summary"][0]
    assert "unpaid_holding_cost_mean" in result["policy_summary"][0]
    assert all("censored_demand_days" in row for row in rows)
    assert all("unpaid_holding_cost" in row for row in rows)
    censored_effect = next(
        item for item in result["paired_effects"]
        if item["metric"] == "censored_demand_days"
    )
    assert censored_effect["replications"] == 3

    # Independently reconstruct the primary paired effect from the exported rows.
    by_replication = {}
    for row in rows:
        by_replication.setdefault(row["replication"], {})[row["policy"]] = row
        expected_wealth = row["ending_cash"] + 0.75 * 2 * row["ending_inventory"]
        assert row["terminal_wealth"] == pytest.approx(expected_wealth)
    paired_differences = [
        pair["Information enabled"]["terminal_wealth"]
        - pair["No paid information"]["terminal_wealth"]
        for pair in by_replication.values()
    ]
    reported = next(
        item for item in result["paired_effects"]
        if item["metric"] == "terminal_wealth"
    )
    assert reported["difference_mean"] == pytest.approx(
        sum(paired_differences) / len(paired_differences)
    )


def test_dynamic_sensitivity_endpoint_varies_one_factor_and_returns_paired_effects():
    from backend.main import dynamic_sensitivity

    result = dynamic_sensitivity(
        parameter="information_cost", values_json="[0, 2]",
        replications=3, seed=31, horizon=8, opening_cash=500,
        opening_inventory=0, unit_cost=2, selling_price=5,
        holding_cost=0.01, lead_time=1, service_level=0.9,
        prior_shape=4, prior_rate=1, sample_days=2,
        information_cost=1, recovery_rate=0.75, minimum_cash_reserve=0,
        demand_process="gamma_poisson", regime_persistence=0.9,
        regime_high_multiplier=2.0, initial_high_probability=0.25,
        posterior_discount=1.0,
    )
    assert result["parameter"] == "information_cost"
    assert [row["parameter_value"] for row in result["results"]] == [0, 2]
    assert len(result["results"]) == 2
    for row in result["results"]:
        assert len(row["paired_effects"]) == 5
        wealth = next(x for x in row["paired_effects"] if x["metric"] == "terminal_wealth")
        liability = next(x for x in row["paired_effects"] if x["metric"] == "unpaid_holding_cost")
        assert wealth["replications"] == 3
        assert liability["replications"] == 3
        assert set(row["mean_unpaid_holding_cost_by_policy"]) == {
            "No paid information", "Information enabled"
        }
        assert set(row["mean_censored_demand_days_by_policy"]) == {
            "No paid information", "Information enabled"
        }
        assert {item["metric"] for item in row["paired_effects"]} == {
            "terminal_wealth", "fill_rate", "lost_sales",
            "censored_demand_days", "unpaid_holding_cost",
        }


def test_dynamic_sensitivity_rejects_unapproved_parameters():
    from fastapi import HTTPException
    from backend.main import dynamic_sensitivity

    with pytest.raises(HTTPException):
        dynamic_sensitivity(parameter="selling_price", values_json="[5, 6]")


@pytest.mark.parametrize("parameter,values", [
    ("sample_days", "[1.5, 2]"),
    ("lead_time", "[-1, 2]"),
    ("opening_cash", "[-1, 10]"),
    ("information_cost", "[-1, 2]"),
    ("service_level", "[0, 0.9]"),
    ("prior_shape", "[0, 4]"),
    ("prior_rate", "[-1, 1]"),
    ("recovery_rate", "[0.5, 1.1]"),
    ("minimum_cash_reserve", "[-1, 2]"),
])
def test_dynamic_sensitivity_rejects_values_outside_parameter_domain(parameter, values):
    from fastapi.testclient import TestClient
    from backend.main import app

    response = TestClient(app).post(
        "/api/dynamic-sensitivity",
        data={"parameter": parameter, "values_json": values},
    )
    assert response.status_code == 400


def test_dynamic_sensitivity_exports_replication_level_rows():
    from backend.main import dynamic_sensitivity

    result = dynamic_sensitivity(
        parameter="information_cost", values_json="[0, 2]",
        replications=3, seed=31, horizon=8, opening_cash=500,
        opening_inventory=0, unit_cost=2, selling_price=5,
        holding_cost=0.01, lead_time=1, service_level=0.9,
        prior_shape=4, prior_rate=1, sample_days=2,
        information_cost=1, recovery_rate=0.75, minimum_cash_reserve=0,
        demand_process="gamma_poisson", regime_persistence=0.9,
        regime_high_multiplier=2.0, initial_high_probability=0.25,
        posterior_discount=1.0,
    )
    for point in result["results"]:
        rows = point["replication_results"]
        assert len(rows) == 6
        assert {row["policy"] for row in rows} == {
            "No paid information", "Information enabled"
        }
        assert {row["replication"] for row in rows} == {0, 1, 2}


def test_overdispersed_negative_binomial_process_is_reproducible_and_validated():
    nb_a = simulate_dynamic_episode(
        seed=404, horizon=50, opening_cash=5000, unit_cost=2,
        selling_price=5, lead_time=1, acquire_information=False,
        demand_process="overdispersed_negative_binomial", demand_dispersion=2,
    )
    nb_b = simulate_dynamic_episode(
        seed=404, horizon=50, opening_cash=5000, unit_cost=2,
        selling_price=5, lead_time=1, acquire_information=False,
        demand_process="overdispersed_negative_binomial", demand_dispersion=2,
    )
    assert nb_a == nb_b
    with pytest.raises(ValueError):
        simulate_dynamic_episode(demand_process="unknown")
    with pytest.raises(ValueError):
        simulate_dynamic_episode(demand_dispersion=0)


def test_dynamic_model_robustness_returns_paired_rows_for_both_processes():
    from backend.main import dynamic_model_robustness

    result = dynamic_model_robustness(
        replications=3, seed=44, horizon=10, opening_cash=500,
        opening_inventory=0, unit_cost=2, selling_price=5,
        holding_cost=0.01, lead_time=1, service_level=0.9,
        prior_shape=4, prior_rate=1, sample_days=2,
        information_cost=1, recovery_rate=0.75, minimum_cash_reserve=0, demand_dispersion=2,
    )
    assert [x["demand_process"] for x in result["results"]] == [
        "gamma_poisson", "overdispersed_negative_binomial"
    ]
    for process in result["results"]:
        rows = process["replication_results"]
        assert len(rows) == 6
        assert {row["policy"] for row in rows} == {
            "No paid information", "Information enabled"
        }
        assert len(process["paired_effects"]) >= 1


def test_analysis_api_returns_all_forecast_origin_rows_for_export():
    from fastapi.testclient import TestClient
    from backend.main import app

    client = TestClient(app)
    csv = "date,sku,quantity\n" + "".join(
        f"2025-01-{day:02d},A,{(day * 7) % 19}\n"
        for day in range(1, 31)
    )
    response = client.post(
        "/api/analyze",
        files={"file": ("sales.csv", csv, "text/csv")},
        data={
            "date_column": "date",
            "product_column": "sku",
            "quantity_column": "quantity",
            "selected_product": "A",
        },
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    quality = payload["data_quality"]
    assert quality["input_rows"] == 30
    assert quality["valid_selected_sku_rows"] == 29
    assert quality["excluded_rows"] == 1
    assert payload["date_range"]["start"] == "2025-01-01"
    assert payload["date_range"]["end"] == "2025-01-30"
    assert payload["final_holdout"]["available"] is True
    assert payload["final_holdout"]["holdout_observations"] == 5
    pattern = payload["demand_pattern"]
    assert pattern["classification"] in {"smooth", "intermittent", "erratic", "lumpy", "insufficient non-zero observations"}
    assert pattern["positive_observations"] > 0
    assert pattern["average_demand_interval"] >= 1
    assert pattern["positive_demand_cv_squared"] is not None
    rows = payload["forecast_predictions"]
    assert {"Lower 80", "Upper 80", "Lower 95", "Upper 95"} <= rows[0].keys()
    assert {"lower_80", "upper_80", "interval_80_width"} <= payload["series"][0].keys()
    assert len(rows) == payload["validation"]["origins"] * 8
    assert {row["Method"] for row in rows} == {
        "Historical average", "7-day moving average",
        "Seasonal naive (7-day)", "Seasonal average (4-week)",
        "Exponential smoothing", "Croston SBA",
        "TSB intermittent", "Holt linear trend",
    }
    assert all({"Date", "Origin", "Actual", "Forecast", "Training observations"} <= row.keys() for row in rows)


def test_rolling_origin_metrics_include_bias_and_median_absolute_error():
    from advanced_models import rolling_origin_backtest

    scores, predictions = rolling_origin_backtest(
        [2, 4, 3, 5, 4, 6, 5, 7, 6, 8, 7, 9],
        initial_window=8,
    )
    assert {"Bias (forecast - actual)", "Median AE", "Residual ACF(1)"} <= set(scores.columns)
    row = scores.iloc[0]
    method_rows = predictions[predictions["Method"] == row["Method"]]
    expected_bias = (method_rows["Forecast"] - method_rows["Actual"]).mean()
    assert row["Bias (forecast - actual)"] == pytest.approx(expected_bias)
    assert row["Median AE"] >= 0


def test_markov_regime_switching_is_reproducible_and_changes_demand_environment():
    regime_a = simulate_dynamic_episode(
        seed=510, horizon=90, opening_cash=10000, unit_cost=2,
        selling_price=5, lead_time=1, acquire_information=False,
        demand_process="markov_regime_switching",
        regime_persistence=1.0, regime_high_multiplier=3.0,
        initial_high_probability=1.0,
    )
    regime_b = simulate_dynamic_episode(
        seed=510, horizon=90, opening_cash=10000, unit_cost=2,
        selling_price=5, lead_time=1, acquire_information=False,
        demand_process="markov_regime_switching",
        regime_persistence=1.0, regime_high_multiplier=3.0,
        initial_high_probability=1.0,
    )
    stationary = simulate_dynamic_episode(
        seed=510, horizon=90, opening_cash=10000, unit_cost=2,
        selling_price=5, lead_time=1, acquire_information=False,
        demand_process="gamma_poisson",
    )
    assert regime_a == regime_b
    assert regime_a.total_demand > stationary.total_demand
    with pytest.raises(ValueError):
        simulate_dynamic_episode(regime_persistence=1.1)
    with pytest.raises(ValueError):
        simulate_dynamic_episode(regime_high_multiplier=1.0)


def test_markov_regime_experiment_returns_paired_policy_rows():
    from backend.main import dynamic_regime_experiment

    result = dynamic_regime_experiment(
        replications=3, seed=45, horizon=12, opening_cash=1000,
        opening_inventory=0, unit_cost=2, selling_price=5,
        holding_cost=0.01, lead_time=1, service_level=0.9,
        prior_shape=4, prior_rate=1, sample_days=2,
        information_cost=1, recovery_rate=0.75,
        regime_persistence=0.9, regime_high_multiplier=2.5,
        initial_high_probability=0.3, minimum_cash_reserve=0,
        posterior_discount=1.0,
    )
    rows = result["replication_results"]
    assert len(rows) == 6
    assert {row["policy"] for row in rows} == {
        "No paid information", "Information enabled"
    }
    assert {row["replication"] for row in rows} == {0, 1, 2}
    assert (pd.DataFrame(rows).groupby("replication")["total_demand"].nunique() == 1).all()
    wealth = next(x for x in result["paired_effects"] if x["metric"] == "terminal_wealth")
    assert wealth["replications"] == 3


def test_prequential_forecast_intervals_do_not_use_current_or_future_actuals():
    from advanced_models import rolling_origin_backtest

    series = [3, 5, 4, 7, 6, 8, 5, 9, 7, 11, 8, 10, 9, 13, 11, 14, 12, 15, 13, 16]
    _, original = rolling_origin_backtest(series, initial_window=8)
    method = "Historical average"
    origin = 13
    original_row = original[(original["Method"] == method) & (original["Origin"] == origin)].iloc[0]
    assert pd.notna(original_row["Lower 80"])
    assert pd.notna(original_row["Upper 95"])
    changed = list(series)
    changed[origin] += 500
    _, revised = rolling_origin_backtest(changed, initial_window=8)
    revised_row = revised[(revised["Method"] == method) & (revised["Origin"] == origin)].iloc[0]
    for column in ("Forecast", "Lower 80", "Upper 80", "Lower 95", "Upper 95"):
        assert revised_row[column] == pytest.approx(original_row[column])


def test_forecast_interval_scores_only_use_origins_with_calibration_history():
    from advanced_models import rolling_origin_backtest

    scores, predictions = rolling_origin_backtest(
        [2, 4, 3, 5, 4, 6, 5, 7, 6, 8, 7, 9, 8, 10, 9, 11],
        initial_window=8,
    )
    assert {"Lower 80", "Upper 80", "Lower 95", "Upper 95"} <= set(predictions.columns)
    assert {"80% interval coverage (%)", "95% interval coverage (%)", "Interval origins"} <= set(scores.columns)
    for _, group in predictions.groupby("Method"):
        assert group["Lower 80"].notna().sum() == len(group) - 5
    assert (scores["Interval origins"] == predictions.groupby("Method")["Lower 80"].count().to_numpy()).all()


def test_multi_sku_forecast_study_selects_on_training_data_and_exports_predictions():
    from fastapi.testclient import TestClient
    from backend.main import app

    rows = ["date,sku,quantity"]
    for day in range(1, 31):
        rows.append(f"2025-01-{day:02d},SKU-A,{(day * 7) % 19 + 1}")
        rows.append(f"2025-01-{day:02d},SKU-B,{(day * 3) % 11 + 1}")
        rows.append(f"2025-01-{day:02d},SKU-C,{(day * 5) % 13 + 1}")
    response = TestClient(app).post(
        "/api/analyze-multiple",
        files={"file": ("sales.csv", "\n".join(rows), "text/csv")},
        data={
            "date_column": "date",
            "product_column": "sku",
            "quantity_column": "quantity",
            "max_products": 3,
        },
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["selected_skus"] == 3
    assert payload["data_quality"]["input_rows"] == 90
    assert payload["data_quality"]["valid_rows"] == 90
    assert payload["data_quality"]["excluded_rows"] == 0
    assert len(payload["sku_summary"]) == 3
    assert len(payload["method_summary"]) == 8
    for sku in payload["sku_summary"]:
        ranked = sku["validation_methods"]
        assert len(ranked) == 8
        assert [row["rank"] for row in ranked] == list(range(1, 9))
        assert sku["Best method"] == ranked[0]["method"]
        assert sku["Best MAE"] == pytest.approx(ranked[0]["mae"])
    assert len(payload["forecast_predictions"]) == 3 * (5 * 8 + 5)
    assert all(row["SKU"] in {"SKU-A", "SKU-B", "SKU-C"} for row in payload["forecast_predictions"])
    assert payload["statistical_comparison"]["available"] is True
    assert payload["statistical_comparison"]["comparison_metric"].startswith("MASE")
    assert len(payload["statistical_comparison"]["pairwise_tests"]) == 28
    assert all("median_mase_difference_a_minus_b" in row for row in payload["statistical_comparison"]["pairwise_tests"])
    assert all("Training observations" in row for row in payload["forecast_predictions"])
    assert {row["split"] for row in payload["forecast_predictions"]} == {"validation", "holdout"}
    assert sum(row["split"] == "validation" for row in payload["forecast_predictions"]) == 3 * 5 * 8
    assert sum(row["split"] == "holdout" for row in payload["forecast_predictions"]) == 3 * 5
    assert "targeted at 60%" in payload["selection_rule"]
    assert "at least five validation origins" in payload["selection_rule"]


def test_multi_sku_forecast_study_rejects_invalid_product_count():
    from fastapi.testclient import TestClient
    from backend.main import app

    response = TestClient(app).post(
        "/api/analyze-multiple",
        files={"file": ("sales.csv", "date,sku,quantity\n2025-01-01,A,1", "text/csv")},
        data={"date_column": "date", "product_column": "sku", "quantity_column": "quantity", "max_products": 1},
    )
    assert response.status_code == 400


def test_weekly_seasonal_forecasts_use_only_prior_matching_weekdays():
    from advanced_models import forecast_demand

    history = np.arange(1, 29, dtype=float)
    assert forecast_demand(history, "Seasonal naive (7-day)") == pytest.approx(history[-7])
    assert forecast_demand(history, "Seasonal average (4-week)") == pytest.approx(
        np.mean([history[-7], history[-14], history[-21], history[-28]])
    )
    short = history[:12]
    assert forecast_demand(short, "Seasonal naive (7-day)") == pytest.approx(short[-7])
    assert forecast_demand(short, "Seasonal average (4-week)") == pytest.approx(np.mean(short[-7:]))


def test_minimum_cash_reserve_limits_procurement_and_information_spend():
    constrained = simulate_dynamic_episode(
        seed=812, horizon=2, opening_cash=100, opening_inventory=0,
        unit_cost=10, selling_price=20, holding_cost=0, lead_time=1,
        service_level=0.9, prior_shape=100, prior_rate=1,
        acquire_information=False, minimum_cash_reserve=80,
    )
    unconstrained = simulate_dynamic_episode(
        seed=812, horizon=2, opening_cash=100, opening_inventory=0,
        unit_cost=10, selling_price=20, holding_cost=0, lead_time=1,
        service_level=0.9, prior_shape=100, prior_rate=1,
        acquire_information=False, minimum_cash_reserve=0,
    )
    assert constrained.procurement_cost <= 20
    assert unconstrained.procurement_cost > constrained.procurement_cost
    no_info = simulate_dynamic_episode(
        seed=813, horizon=8, opening_cash=100, opening_inventory=0,
        unit_cost=10, selling_price=20, lead_time=1,
        information_cost=5, minimum_cash_reserve=96,
    )
    assert no_info.information_days == 0
    with pytest.raises(ValueError):
        simulate_dynamic_episode(minimum_cash_reserve=-1)


def test_minimum_cash_reserve_is_a_valid_sensitivity_parameter():
    from backend.main import dynamic_sensitivity

    result = dynamic_sensitivity(
        parameter="minimum_cash_reserve", values_json="[0, 100]",
        replications=3, seed=32, horizon=8, opening_cash=500,
        opening_inventory=0, unit_cost=2, selling_price=5,
        holding_cost=0.01, lead_time=1, service_level=0.9,
        prior_shape=4, prior_rate=1, sample_days=2,
        information_cost=1, recovery_rate=0.75,
        minimum_cash_reserve=0, demand_process="gamma_poisson",
        regime_persistence=0.9, regime_high_multiplier=2.0,
        initial_high_probability=0.25, posterior_discount=1.0,
    )
    assert result["parameter"] == "minimum_cash_reserve"
    assert [x["parameter_value"] for x in result["results"]] == [0, 100]


def test_posterior_discount_one_matches_stationary_baseline_and_lower_discount_is_valid():
    baseline = simulate_dynamic_episode(seed=812, horizon=35, posterior_discount=1.0)
    explicit = simulate_dynamic_episode(seed=812, horizon=35)
    assert baseline == explicit
    adaptive = simulate_dynamic_episode(
        seed=812, horizon=35, demand_process="markov_regime_switching",
        regime_persistence=0.95, regime_high_multiplier=2.5,
        posterior_discount=0.85,
    )
    assert np.isfinite(adaptive.posterior_mean_daily)
    assert adaptive.posterior_mean_daily >= 0

def test_posterior_discount_rejects_invalid_values():
    import pytest
    for value in (0, -0.1, 1.01, float("nan")):
        with pytest.raises(ValueError, match="Posterior discount"):
            simulate_dynamic_episode(posterior_discount=value)
 
def test_discount_sensitivity_can_run_under_markov_regime_switching():
    from fastapi.testclient import TestClient
    from backend.main import app
    response = TestClient(app).post(
        "/api/dynamic-sensitivity",
        data={
            "parameter": "posterior_discount",
            "values_json": "[1.0, 0.8]",
            "replications": "3", "seed": "191", "horizon": "18",
            "demand_process": "markov_regime_switching",
            "regime_persistence": "0.95",
            "regime_high_multiplier": "2.0",
            "initial_high_probability": "0.4", "posterior_discount": "0.85",
            "opening_cash": "10000", "opening_inventory": "0",
            "unit_cost": "4", "selling_price": "9", "holding_cost": "0.02",
            "lead_time": "3", "service_level": "0.9",
            "prior_shape": "4", "prior_rate": "1",
            "sample_days": "3", "information_cost": "5",
            "recovery_rate": "0.75", "minimum_cash_reserve": "0",
        },
    )
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["baseline_configuration"]["demand_process"] == "markov_regime_switching"
    assert result["baseline_configuration"]["regime_persistence"] == 0.95
    assert result["baseline_configuration"]["posterior_discount"] == 0.85
    assert [row["parameter_value"] for row in result["results"]] == [1.0, 0.8]
    for row in result["results"]:
        assert len(row["replication_results"]) == 6
        assert {item["policy"] for item in row["replication_results"]} == {
            "Information enabled", "No paid information"
        }
        paired = {}
        for item in row["replication_results"]:
            paired.setdefault(item["replication"], []).append(item)
        assert all(len(pair) == 2 for pair in paired.values())
        assert all(pair[0]["total_demand"] == pair[1]["total_demand"] for pair in paired.values())


def test_dynamic_sensitivity_rejects_unknown_demand_process():
    from fastapi.testclient import TestClient
    from backend.main import app
    response = TestClient(app).post(
        "/api/dynamic-sensitivity",
        data={"parameter": "posterior_discount", "values_json": "[1.0, 0.8]",
              "demand_process": "unsupported_process"},
    )
    assert response.status_code == 400


def test_research_package_contains_ledger_replications_and_integrity_manifest():
    import csv
    import hashlib
    import io
    import json
    import zipfile
    from fastapi.testclient import TestClient
    from backend.main import app

    ledger = [
        {
            "kind": "Policy comparison",
            "timestamp": "2026-12-17T10:00:00Z",
            "configuration": {"seed": 17, "horizon": 10},
            "result": {"terminal_wealth": 120.0},
            "replication_results": [
                {"replication": 0, "policy": "Information enabled", "terminal_wealth": 120.0},
                {"replication": 0, "policy": "No paid information", "terminal_wealth": 110.0},
            ],
            "daily_series": [{"date": "2026-01-01", "demand": 4.0, "period": "train"}],
            "forecast_predictions": [{"Origin": 1, "Method": "Historical average", "Actual": 5.0, "Forecast": 4.0}],
        },
        {
            "kind": "Sensitivity",
            "timestamp": "2026-12-17T10:05:00Z",
            "result": {"results": [
                {"parameter_value": 0.8, "replication_results": [
                    {"replication": 0, "policy": "Information enabled"},
                ]},
            ]},
        },
    ]
    response = TestClient(app).post(
        "/api/research-package",
        data={"ledger_json": json.dumps(ledger)},
    )
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/zip")
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        names = set(archive.namelist())
        assert {
            "experiment_ledger.json", "experiment_index.csv",
            "replication_results.csv", "calibrated_daily_series.csv", "forecast_predictions.csv", "paired_policy_differences.csv",
            "manifest.json", "README.txt",
        }.issubset(names)
        manifest = json.loads(archive.read("manifest.json"))
        assert manifest["package_format"] == "INVENTRA-research-package-v1"
        assert "source_commit" in manifest and "source_ref" in manifest
        assert manifest["experiment_count"] == 2
        assert manifest["replication_row_count"] == 3
        assert manifest["daily_series_row_count"] == 1
        assert manifest["forecast_prediction_row_count"] == 1
        assert manifest["paired_policy_difference_row_count"] == 1
        daily_rows = list(csv.DictReader(io.StringIO(archive.read("calibrated_daily_series.csv").decode())))
        assert len(daily_rows) == 1 and daily_rows[0]["demand"] == "4.0"
        forecast_rows = list(csv.DictReader(io.StringIO(archive.read("forecast_predictions.csv").decode())))
        assert len(forecast_rows) == 1 and forecast_rows[0]["Method"] == "Historical average"
        paired_rows = list(csv.DictReader(io.StringIO(archive.read("paired_policy_differences.csv").decode())))
        assert len(paired_rows) == 1
        assert float(paired_rows[0]["terminal_wealth_difference_enabled_minus_control"]) == 10.0
        for name, details in manifest["files"].items():
            data = archive.read(name)
            assert hashlib.sha256(data).hexdigest() == details["sha256"]
        rows = list(csv.DictReader(io.StringIO(archive.read("replication_results.csv").decode())))
        assert len(rows) == 3
        assert {row["experiment_kind"] for row in rows} == {"Policy comparison", "Sensitivity"}


def test_research_package_rejects_invalid_ledger_shapes():
    from fastapi.testclient import TestClient
    from backend.main import app
    client = TestClient(app)
    assert client.post("/api/research-package", data={"ledger_json": "{}"}).status_code == 400
    assert client.post("/api/research-package", data={"ledger_json": "[1,2]"}).status_code == 400


def test_demand_calibration_aggregates_daily_series_and_uses_chronological_holdout():
    from datetime import date, timedelta
    from fastapi.testclient import TestClient
    from backend.main import app

    rows = ["OrderDate,Units,SKU"]
    start = date(2026, 1, 1)
    for index in range(20):
        rows.append(f"{start + timedelta(days=2 * index)},{index % 7 + 1},SKU-A")
    response = TestClient(app).post(
        "/api/demand-calibration",
        files={"file": ("sales.csv", "\n".join(rows), "text/csv")},
        data={
            "date_column": "OrderDate", "demand_column": "Units",
            "sku_column": "SKU", "sku_value": "SKU-A",
            "train_fraction": "0.8",
        },
    )
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["transaction_rows_used"] == 20
    assert result["calendar_days"] == 39
    assert result["training"]["days"] == 31
    assert result["test"]["days"] == 8
    assert result["training"]["zero_demand_share"] > 0
    assert len(result["training_day_of_week_mean"]) == 7
    assert result["gamma_poisson_moment_match"]["identified"] is True
    assert len(result["forecast_metrics"]) == 8
    assert len(result["forecast_predictions"]) == 8 * 8
    assert min(row["Origin"] for row in result["forecast_predictions"]) == 31
    assert all(row["Training observations"] == row["Origin"] for row in result["forecast_predictions"])
    assert result["daily_series"][0]["period"] == "train"
    assert result["daily_series"][-1]["period"] == "test"
    assert result["limitations"]


def test_demand_calibration_rejects_too_short_or_invalid_inputs():
    from fastapi.testclient import TestClient
    from backend.main import app
    client = TestClient(app)
    short = "Date,Units\n2026-01-01,3\n2026-01-02,2"
    response = client.post(
        "/api/demand-calibration",
        files={"file": ("short.csv", short, "text/csv")},
        data={"date_column": "Date", "demand_column": "Units"},
    )
    assert response.status_code == 400
    invalid = client.post(
        "/api/demand-calibration",
        files={"file": ("short.csv", short, "text/csv")},
        data={"date_column": "Missing", "demand_column": "Units"},
    )
    assert invalid.status_code == 400



def test_paired_bootstrap_rejects_invalid_bootstrap_counts_and_duplicate_rows():
    from dynamic_engine import paired_bootstrap_effects
    detail, _ = compare_information_policies(
        replications=3, seed=17, horizon=8, opening_cash=300,
        unit_cost=2, selling_price=5, lead_time=1, information_cost=1,
    )
    for count in (0, 99, -10, 100.5, True):
        with pytest.raises(ValueError):
            paired_bootstrap_effects(
                detail, metrics=["terminal_wealth"], bootstrap_samples=count
            )
    duplicated = pd.concat([detail, detail.iloc[[0]]], ignore_index=True)
    with pytest.raises(ValueError, match="exactly one row"):
        paired_bootstrap_effects(
            duplicated, metrics=["terminal_wealth"], bootstrap_samples=100
        )


def test_paired_bootstrap_rejects_missing_and_non_finite_metrics():
    from dynamic_engine import paired_bootstrap_effects
    with pytest.raises(ValueError, match="missing required columns"):
        paired_bootstrap_effects(
            pd.DataFrame({"replication": [0, 0], "policy": ["Information enabled", "No paid information"]}),
            metrics=["terminal_wealth"], bootstrap_samples=100,
        )
    detail, _ = compare_information_policies(
        replications=3, seed=19, horizon=8, opening_cash=300,
        unit_cost=2, selling_price=5, lead_time=1, information_cost=1,
    )
    detail.loc[detail.index[0], "terminal_wealth"] = np.inf
    with pytest.raises(ValueError, match="finite numeric"):
        paired_bootstrap_effects(
            detail, metrics=["terminal_wealth"], bootstrap_samples=100
        )



def test_paired_bootstrap_rejects_incomplete_replication_pairs():
    from dynamic_engine import paired_bootstrap_effects
    detail, _ = compare_information_policies(
        replications=4, seed=23, horizon=8, opening_cash=300,
        unit_cost=2, selling_price=5, lead_time=1, information_cost=1,
    )
    incomplete = detail[~((detail["replication"] == 2) & (detail["policy"] == "Information enabled"))]
    with pytest.raises(ValueError, match="both paired policies"):
        paired_bootstrap_effects(
            incomplete, metrics=["terminal_wealth"], bootstrap_samples=100
        )
    unexpected = detail.copy()
    unexpected.loc[0, "policy"] = "Other policy"
    with pytest.raises(ValueError, match="expected paired policy labels"):
        paired_bootstrap_effects(
            unexpected, metrics=["terminal_wealth"], bootstrap_samples=100
        )



@pytest.mark.parametrize("field,value", [
    ("horizon", float("inf")), ("horizon", float("nan")),
    ("horizon", 2.5), ("horizon", True),
    ("lead_time", float("inf")), ("lead_time", -0.5),
    ("sample_days", float("nan")), ("sample_days", 0),
    ("opening_inventory", 1.25), ("opening_inventory", True),
    ("demand_shock_day", float("inf")), ("demand_shock_day", 1.5),
    ("demand_shock_day", True), ("seed", -1), ("seed", 1.5),
    ("seed", True),
])
def test_dynamic_simulation_rejects_invalid_integer_and_seed_inputs(field, value):
    from dynamic_engine import simulate_dynamic_episode
    kwargs = {field: value}
    with pytest.raises(ValueError):
        simulate_dynamic_episode(**kwargs)



@pytest.mark.parametrize("replications", [float("nan"), float("inf"), 1.5, True, 1])
def test_policy_comparison_rejects_invalid_replication_counts(replications):
    from dynamic_engine import compare_information_policies
    with pytest.raises(ValueError):
        compare_information_policies(replications=replications, horizon=4)


@pytest.mark.parametrize("seed", [-1, 1.5, True])
def test_policy_comparison_rejects_invalid_seeds(seed):
    from dynamic_engine import compare_information_policies
    with pytest.raises(ValueError):
        compare_information_policies(replications=2, seed=seed, horizon=4)


@pytest.mark.parametrize("samples", [float("nan"), float("inf"), 99.5, True, 0])
def test_paired_bootstrap_rejects_invalid_sample_count_types(samples):
    from dynamic_engine import paired_bootstrap_effects
    detail, _ = compare_information_policies(
        replications=2, seed=29, horizon=5, opening_cash=100,
        unit_cost=2, selling_price=5, lead_time=1, information_cost=1,
    )
    with pytest.raises(ValueError):
        paired_bootstrap_effects(
            detail, metrics=["terminal_wealth"], bootstrap_samples=samples
        )


def test_paired_bootstrap_rejects_invalid_metric_specification_and_seed():
    from dynamic_engine import paired_bootstrap_effects
    detail, _ = compare_information_policies(
        replications=2, seed=31, horizon=5, opening_cash=100,
        unit_cost=2, selling_price=5, lead_time=1, information_cost=1,
    )
    for metrics in ("terminal_wealth", ["terminal_wealth", ""], ["terminal_wealth", 1]):
        with pytest.raises(ValueError):
            paired_bootstrap_effects(detail, metrics=metrics, bootstrap_samples=100)
    with pytest.raises(ValueError):
        paired_bootstrap_effects(
            detail, metrics=["terminal_wealth"], bootstrap_samples=100, seed=-1
        )



@pytest.mark.parametrize("parameter,value", [
    ("prior_shape", True),
    ("prior_rate", False),
    ("holding_cost", True),
    ("information_cost", False),
    ("recovery_rate", True),
    ("minimum_cash_reserve", False),
    ("demand_shock_multiplier", True),
    ("demand_dispersion", False),
    ("regime_persistence", True),
    ("initial_high_probability", False),
    ("posterior_discount", True),
])
def test_dynamic_simulator_rejects_boolean_numeric_assumptions(parameter, value):
    with pytest.raises(ValueError):
        simulate_dynamic_episode(**{parameter: value})


def test_paired_bootstrap_rejects_empty_metric_list_and_non_dataframe():
    from dynamic_engine import paired_bootstrap_effects
    with pytest.raises(ValueError):
        paired_bootstrap_effects(pd.DataFrame(), metrics=[], bootstrap_samples=100)
    with pytest.raises(ValueError):
        paired_bootstrap_effects(None, metrics=["terminal_wealth"], bootstrap_samples=100)


@pytest.mark.parametrize("lead_time,expected", [(0, 1), (1, 1), (2, 2), (7, 7)])
def test_lead_time_protection_window_matches_arrival_timing(lead_time, expected):
    from dynamic_engine import _lead_protection_days

    assert _lead_protection_days(lead_time) == expected


def test_dynamic_episode_does_not_buy_information_when_no_order_can_arrive():
    result = simulate_dynamic_episode(
        seed=17, horizon=10, opening_cash=1000, opening_inventory=0,
        unit_cost=2, selling_price=8, lead_time=10, information_cost=1,
        acquire_information=True,
    )
    assert result.information_days == 0
    assert result.information_cost == 0
    assert result.procurement_cost == 0


def test_gamma_poisson_value_of_information_matches_exact_small_benchmark():
    """Cross-check the Monte Carlo VOI estimate against discrete integration."""
    from scipy.stats import nbinom
    from advanced_models import value_of_information_gamma_poisson

    shape, rate = 2.0, 1.0
    sample_days, protection_days = 5, 3
    underage_cost, overage_cost = 5.0, 1.0
    fractile = underage_cost / (underage_cost + overage_cost)

    # Exact prior predictive baseline decision and loss.
    baseline_q = int(nbinom.ppf(
        fractile, shape, rate / (rate + protection_days)
    ))
    future_demand = np.arange(0, 301)
    prior_future_pmf = nbinom.pmf(
        future_demand, shape, rate / (rate + protection_days)
    )
    baseline_loss = np.sum(
        prior_future_pmf * (
            underage_cost * np.maximum(future_demand - baseline_q, 0)
            + overage_cost * np.maximum(baseline_q - future_demand, 0)
        )
    )

    # Integrate over the prior-predictive distribution of the information
    # sample, then evaluate each posterior-predictive optimal decision.
    signal_values = np.arange(0, 81)
    signal_pmf = nbinom.pmf(
        signal_values, shape, rate / (rate + sample_days)
    )
    posterior_rate = rate + sample_days
    future_p = posterior_rate / (posterior_rate + protection_days)
    conditional_losses = []
    for signal in signal_values:
        posterior_shape = shape + signal
        order_q = int(nbinom.ppf(fractile, posterior_shape, future_p))
        future_pmf = nbinom.pmf(
            future_demand, posterior_shape, future_p
        )
        conditional_losses.append(np.sum(
            future_pmf * (
                underage_cost * np.maximum(future_demand - order_q, 0)
                + overage_cost * np.maximum(order_q - future_demand, 0)
            )
        ))
    exact_gross_voi = baseline_loss - np.sum(
        signal_pmf * np.asarray(conditional_losses)
    )

    simulated = value_of_information_gamma_poisson(
        prior_shape=shape, prior_rate=rate,
        sample_days=sample_days, protection_days=protection_days,
        underage_cost=underage_cost, overage_cost=overage_cost,
        information_cost=0, simulations=100_000, seed=42,
    )
    assert exact_gross_voi == pytest.approx(3.8819, abs=0.01)
    assert simulated["gross_value_of_information"] == pytest.approx(
        exact_gross_voi, abs=0.25
    )


def test_forecast_backtest_exactly_scores_repeating_weekly_seasonality():
    from advanced_models import rolling_origin_backtest

    week = np.array([3, 7, 2, 9, 4, 8, 1], dtype=float)
    series = np.tile(week, 12)
    scores, predictions = rolling_origin_backtest(series, initial_window=28)
    seasonal = scores.set_index("Method").loc["Seasonal naive (7-day)"]
    seasonal_predictions = predictions[
        predictions["Method"] == "Seasonal naive (7-day)"
    ]
    assert seasonal["MAE"] == pytest.approx(0.0)
    assert seasonal["RMSE"] == pytest.approx(0.0)
    assert np.allclose(
        seasonal_predictions["Forecast"].to_numpy(),
        seasonal_predictions["Actual"].to_numpy(),
    )


def test_forecast_backtest_exposes_bias_after_a_level_shift():
    from advanced_models import rolling_origin_backtest

    series = np.concatenate([np.full(30, 5.0), np.full(20, 20.0)])
    scores, _ = rolling_origin_backtest(series, initial_window=30)
    historical = scores.set_index("Method").loc["Historical average"]
    assert historical["Bias (forecast - actual)"] < 0
    assert historical["MAE"] > 0


def test_holding_cost_cannot_create_unexplained_negative_cash():
    result = simulate_dynamic_episode(
        seed=4, horizon=3, opening_cash=0, opening_inventory=100,
        unit_cost=4, selling_price=1, holding_cost=10, lead_time=2,
        prior_shape=1, prior_rate=100, acquire_information=False,
    )
    assert result.ending_cash >= 0
    assert result.unpaid_holding_cost > 0
    assert result.holding_cost >= result.unpaid_holding_cost
    assert result.terminal_wealth == pytest.approx(
        result.ending_cash
        + result.ending_inventory * 4 * 0.75
        - result.unpaid_holding_cost
    )



def test_dynamic_episode_counts_stockout_days_as_censored_observations():
    result = simulate_dynamic_episode(
        seed=12, horizon=8, opening_cash=0, opening_inventory=0,
        unit_cost=4, selling_price=8, lead_time=1,
        prior_shape=100, prior_rate=1, acquire_information=False,
    )
    assert result.censored_demand_days == 8
    assert result.lost_sales == result.total_demand
    assert result.censored_demand_days <= 8


def test_paired_policy_summary_and_effects_include_censored_observation_days():
    from dynamic_engine import paired_bootstrap_effects

    detail, summary = compare_information_policies(
        replications=4, seed=56, horizon=10, opening_cash=0,
        opening_inventory=0, unit_cost=4, selling_price=8,
        lead_time=1, prior_shape=100, prior_rate=1,
    )
    assert "censored_demand_days" in detail.columns
    assert "censored_demand_days" in summary.columns.get_level_values(0)
    effects = paired_bootstrap_effects(
        detail, metrics=["censored_demand_days"],
        seed=7, bootstrap_samples=100,
    )
    assert effects[0]["metric"] == "censored_demand_days"
    assert effects[0]["replications"] == 4
