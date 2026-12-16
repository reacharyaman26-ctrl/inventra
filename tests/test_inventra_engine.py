import numpy as np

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
    assert len(table) == 6
    assert recommendation["selected"]["method"] in {
        "Historical average",
        "7-day moving average",
        "Exponential smoothing",
    }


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
