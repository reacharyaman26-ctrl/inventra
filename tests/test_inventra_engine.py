import numpy as np
import pytest

from inventra_engine import evaluate_policies, simulate_policy


def test_zero_lead_time_replenishment_and_accounting():
    result = simulate_policy(
        [1, 1, 1],
        [1, 1],
        method="Historical average",
        safety_stock=0,
        opening_cash=10,
        opening_inventory=0,
        unit_cost=1,
        selling_price=2,
        daily_holding_cost=0,
        lead_time=0,
        inventory_recovery=1,
    )
    assert result.units_sold == 2
    assert result.stockout_units == 0
    assert result.fill_rate == 100
    assert result.ending_cash >= 0
    assert np.isclose(
        result.terminal_wealth,
        result.ending_cash + result.ending_inventory,
    )


def test_positive_lead_time_orders_arrive_after_lead_time():
    result = simulate_policy(
        [1, 1, 1],
        [1, 1],
        method="Historical average",
        safety_stock=0,
        opening_cash=10,
        opening_inventory=0,
        unit_cost=1,
        selling_price=2,
        daily_holding_cost=0,
        lead_time=1,
        inventory_recovery=1,
    )
    assert result.units_sold <= 1
    assert result.stockout_units >= 1
    assert result.ending_cash >= 0


def test_policy_selection_reports_infeasible_service_target():
    table, recommendation = evaluate_policies(
        [1, 1, 1, 1],
        [10, 10],
        opening_cash=0,
        opening_inventory=0,
        unit_cost=1,
        selling_price=2,
        daily_holding_cost=0,
        lead_time=1,
        service_target=99,
        inventory_recovery=0.75,
        safety_stock_grid=[0, 1],
    )
    assert not table.empty
    assert recommendation["service_feasible"] is False
    assert "No tested policy reached" in recommendation["status"]
    assert recommendation["selected"]["fill_rate"] == table["fill_rate"].max()


def test_invalid_recovery_rate_is_rejected():
    try:
        simulate_policy(
            [1], [1],
            method="Historical average",
            safety_stock=0,
            opening_cash=10,
            opening_inventory=0,
            unit_cost=1,
            selling_price=2,
            daily_holding_cost=0,
            lead_time=0,
            inventory_recovery=1.5,
        )
    except ValueError:
        return
    raise AssertionError("Expected invalid recovery rate to raise ValueError")



def test_negative_demand_is_rejected():
    try:
        simulate_policy(
            [1, -1], [1],
            method="Historical average",
            safety_stock=0,
            opening_cash=10,
            opening_inventory=0,
            unit_cost=1,
            selling_price=2,
            daily_holding_cost=0,
            lead_time=0,
            inventory_recovery=1,
        )
    except ValueError:
        return
    raise AssertionError("Expected negative demand to raise ValueError")


def test_negative_opening_cash_is_rejected():
    try:
        simulate_policy(
            [1], [1],
            method="Historical average",
            safety_stock=0,
            opening_cash=-10,
            opening_inventory=0,
            unit_cost=1,
            selling_price=2,
            daily_holding_cost=0,
            lead_time=0,
            inventory_recovery=1,
        )
    except ValueError:
        return
    raise AssertionError("Expected negative opening cash to raise ValueError")



def test_policy_evaluation_accepts_generator_inputs():
    table, recommendation = evaluate_policies(
        (x for x in [2, 2, 2, 2]),
        (x for x in [2, 3]),
        opening_cash=20,
        opening_inventory=0,
        unit_cost=1,
        selling_price=2,
        daily_holding_cost=0,
        lead_time=0,
        service_target=50,
        inventory_recovery=1,
        safety_stock_grid=(x for x in [0, 2]),
    )
    assert len(table) == 16
    from advanced_models import FORECAST_METHODS
    assert recommendation["selected"]["method"] in set(FORECAST_METHODS)


def test_fractional_lead_time_is_rejected():
    try:
        simulate_policy(
            [1, 1], [1],
            method="Historical average",
            safety_stock=0,
            opening_cash=10,
            opening_inventory=0,
            unit_cost=1,
            selling_price=2,
            daily_holding_cost=0,
            lead_time=1.5,
            inventory_recovery=1,
        )
    except ValueError:
        return
    raise AssertionError("Expected fractional lead time to raise ValueError")


def test_advanced_forecasts_are_nonnegative_and_available():
    from advanced_models import FORECAST_METHODS, forecast_demand

    history = [0, 0, 4, 0, 0, 6, 0, 0, 5, 0, 3, 0]
    assert len(FORECAST_METHODS) == 8
    for method in FORECAST_METHODS:
        assert forecast_demand(history, method) >= 0


def test_rolling_origin_backtest_compares_all_models_without_future_rows():
    from advanced_models import FORECAST_METHODS, rolling_origin_backtest

    scores, predictions = rolling_origin_backtest(
        [0, 1, 0, 2, 1, 0, 3, 2, 1, 0, 4, 2, 1, 0, 3],
        initial_window=8,
    )
    assert set(scores["Method"]) == set(FORECAST_METHODS)
    assert predictions["Origin"].min() == 8
    assert predictions["Origin"].max() == 14
    assert (predictions["Training observations"] == predictions["Origin"]).all()


def test_bayesian_poisson_reorder_point_is_integer_and_ordered():
    from advanced_models import bayesian_poisson_reorder_point

    result = bayesian_poisson_reorder_point(
        [1, 0, 2, 1, 3, 0, 2],
        lead_protection_days=4,
        service_level=0.9,
    )
    assert isinstance(result["reorder_point"], int)
    assert result["predictive_mean"] > 0
    assert result["predictive_sd"] > 0


def test_value_of_information_accounts_for_information_cost():
    from advanced_models import value_of_information_gamma_poisson

    result = value_of_information_gamma_poisson(
        prior_shape=2,
        prior_rate=1,
        sample_days=5,
        protection_days=3,
        underage_cost=5,
        overage_cost=1,
        information_cost=100000,
        simulations=1000,
        seed=7,
    )
    assert result["net_value_of_information"] < 0
    assert result["acquire_information"] is False



def test_forecast_models_reject_invalid_smoothing_parameters():
    import pytest
    from advanced_models import forecast_demand
    for alpha, beta in ((0, 0.1), (1.1, 0.1), (0.2, float("nan")),
                        (float("inf"), 0.1), (0.2, -0.1)):
        with pytest.raises(ValueError):
            forecast_demand([1, 2, 3], "Exponential smoothing",
                            alpha=alpha, beta=beta)


def test_rolling_origin_backtest_rejects_invalid_window_and_step():
    import pytest
    from advanced_models import rolling_origin_backtest
    series = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]
    for initial_window, step in ((float("inf"), 1), (float("nan"), 1),
                                 (2.5, 1), (2, 0), (2, -1),
                                 (2, float("inf")), (True, 1)):
        with pytest.raises(ValueError):
            rolling_origin_backtest(series, initial_window=initial_window, step=step)


def test_demand_shift_detector_rejects_invalid_series_and_parameters():
    import pytest
    from advanced_models import detect_demand_shifts
    for series, window, threshold in (
        ([1, 2, float("nan"), 4], 2, 2),
        ([1, -2, 3, 4], 2, 2),
        ([1, 2, 3, 4], 1, 2),
        ([1, 2, 3, 4], 2.5, 2),
        ([1, 2, 3, 4], 2, float("inf")),
        ([[1, 2], [3, 4]], 2, 2),
    ):
        with pytest.raises(ValueError):
            detect_demand_shifts(series, window=window, threshold=threshold)



def test_bayesian_reorder_point_rejects_invalid_parameters():
    import pytest
    from advanced_models import bayesian_poisson_reorder_point
    invalid = [
        {"lead_protection_days": float("inf")},
        {"lead_protection_days": 1.5},
        {"lead_protection_days": True},
        {"service_level": float("nan")},
        {"service_level": 1.0},
        {"prior_shape": float("inf")},
        {"prior_rate": float("nan")},
    ]
    for kwargs in invalid:
        params = {"lead_protection_days": 3, "service_level": 0.9}
        params.update(kwargs)
        with pytest.raises(ValueError):
            bayesian_poisson_reorder_point([1, 2, 0, 3], **params)


def test_value_of_information_rejects_invalid_numeric_controls():
    import pytest
    from advanced_models import value_of_information_gamma_poisson
    invalid = [
        {"prior_shape": float("nan")},
        {"prior_rate": float("inf")},
        {"sample_days": float("inf")},
        {"sample_days": 1.5},
        {"protection_days": True},
        {"simulations": float("nan")},
        {"simulations": 99},
        {"underage_cost": float("inf")},
        {"overage_cost": float("nan")},
        {"information_cost": float("inf")},
        {"seed": -1},
        {"seed": 1.5},
    ]
    for kwargs in invalid:
        with pytest.raises(ValueError):
            value_of_information_gamma_poisson(**kwargs)



def test_forecasting_rejects_unknown_method_even_for_empty_history():
    import pytest
    from advanced_models import forecast_demand
    with pytest.raises(ValueError):
        forecast_demand([], "not-a-forecast-method")


def test_forecasting_rejects_boolean_smoothing_parameters():
    import pytest
    from advanced_models import forecast_demand
    with pytest.raises(ValueError):
        forecast_demand([1, 2, 3], "Exponential smoothing", alpha=True)
    with pytest.raises(ValueError):
        forecast_demand([1, 2, 3], "Holt linear trend", beta=False)


def test_bayesian_reorder_rejects_boolean_prior_and_service_level():
    import pytest
    from advanced_models import bayesian_poisson_reorder_point
    for kwargs in (
        {"prior_shape": True}, {"prior_rate": False}, {"service_level": True}
    ):
        params = {"prior_shape": 2, "prior_rate": 1, "service_level": 0.9}
        params.update(kwargs)
        with pytest.raises(ValueError):
            bayesian_poisson_reorder_point(
                [1, 2, 3], lead_protection_days=2, **params
            )



def test_value_of_information_rejects_boolean_priors_and_costs():
    import pytest
    from advanced_models import value_of_information_gamma_poisson
    for kwargs in (
        {"prior_shape": True}, {"prior_rate": False},
        {"underage_cost": True}, {"overage_cost": False},
        {"information_cost": True},
    ):
        with pytest.raises(ValueError):
            value_of_information_gamma_poisson(**kwargs)


def test_tsb_initialises_once_and_does_not_replay_full_sample_frequency():
    from advanced_models import forecast_demand

    # Initial occurrence probability is 1, followed by two zero-demand days.
    # With beta=0.1 it decays to 0.81; the non-zero size remains 10.
    assert np.isclose(forecast_demand([10, 0, 0], "TSB intermittent", alpha=0.2, beta=0.1), 8.1)
    assert forecast_demand([0, 0, 0], "TSB intermittent") == 0.0


@pytest.mark.parametrize("lead_time,expected", [(0, 1), (1, 1), (2, 2), (7, 7)])
def test_policy_lead_time_protection_window_matches_arrival_timing(lead_time, expected):
    from inventra_engine import _lead_protection_days

    assert _lead_protection_days(lead_time) == expected


def test_shift_detector_uses_strictly_historical_baseline():
    from advanced_models import detect_demand_shifts

    window = 7
    series = [2] * window + [10] * window
    result = detect_demand_shifts(series, window=window, threshold=2.0)

    assert result["Baseline mean"].eq(2.0).all()
    assert result.loc[: 2 * window - 2, "Standardised deviation"].isna().all()
    assert not result.loc[: 2 * window - 2, "Shift flag"].any()
    assert result.loc[2 * window - 1, "Shift flag"]


def test_shift_detector_past_results_are_invariant_to_future_appends():
    import pandas as pd
    from advanced_models import detect_demand_shifts

    prefix = [2, 3, 2, 1, 2, 3, 2, 2, 4, 2, 3, 1, 2, 2, 2, 2, 2, 2]
    extended = prefix + [30, 35, 40, 45, 50, 55]
    prior = detect_demand_shifts(prefix, window=6)
    later = detect_demand_shifts(extended, window=6)

    pd.testing.assert_frame_equal(
        prior,
        later.iloc[: len(prefix)].reset_index(drop=True),
    )
