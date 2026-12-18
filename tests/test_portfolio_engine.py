import pytest
from portfolio_engine import optimise_portfolio


def test_portfolio_allocation_respects_shared_cash_and_returns_all_products():
    products = [
        {"product": "A", "daily_mean": 8, "daily_variance": 10, "unit_cost": 4,
         "selling_price": 10, "on_hand": 0, "lead_time": 2},
        {"product": "B", "daily_mean": 3, "daily_variance": 4, "unit_cost": 2,
         "selling_price": 5, "on_hand": 1, "lead_time": 2},
    ]
    result = optimise_portfolio(products, opening_cash=50)
    assert len(result["allocation"]) == 2
    assert result["cash_allocated"] <= 50 + 1e-8
    assert result["cash_remaining"] >= -1e-8
    assert result["units_ordered"] == sum(x["recommended_order"] for x in result["allocation"])


def test_high_margin_product_receives_allocation_when_other_product_has_negative_value():
    products = [
        {"product": "Good", "daily_mean": 10, "daily_variance": 10, "unit_cost": 2,
         "selling_price": 8, "lead_time": 1},
        {"product": "Bad", "daily_mean": 0, "daily_variance": 0, "unit_cost": 3,
         "selling_price": 1, "lead_time": 1},
    ]
    result = optimise_portfolio(products, opening_cash=20)
    rows = {x["product"]: x for x in result["allocation"]}
    assert rows["Good"]["recommended_order"] > 0
    assert rows["Bad"]["recommended_order"] == 0


def test_portfolio_rejects_invalid_financial_assumptions():
    with pytest.raises(ValueError):
        optimise_portfolio([{"product": "A", "unit_cost": 0}], opening_cash=100)
    with pytest.raises(ValueError):
        optimise_portfolio([], opening_cash=100)



def test_portfolio_search_respects_total_unit_limit():
    product = {"product": "A", "daily_mean": 100, "daily_variance": 100,
               "unit_cost": 1, "selling_price": 10, "lead_time": 2}
    result = optimise_portfolio([product], opening_cash=100, max_total_units=3)
    assert result["units_ordered"] <= 3
    with pytest.raises(ValueError):
        optimise_portfolio([product], opening_cash=100, max_total_units=5001)



def test_supplier_reliability_increases_lead_time_stockout_risk():
    base = {"product": "A", "daily_mean": 5, "daily_variance": 5,
            "unit_cost": 2, "selling_price": 8, "lead_time": 2,
            "on_hand": 8, "moq": 1, "capacity": 100}
    reliable = optimise_portfolio([{**base, "supplier_reliability": 1.0,
                                    "delay_days": 3}], opening_cash=0)
    uncertain = optimise_portfolio([{**base, "supplier_reliability": 0.5,
                                     "delay_days": 3}], opening_cash=0)
    assert (uncertain["allocation"][0]["estimated_lead_time_stockout_probability"]
            > reliable["allocation"][0]["estimated_lead_time_stockout_probability"])


def test_supplier_moq_and_capacity_are_enforced():
    product = {"product": "A", "daily_mean": 20, "daily_variance": 20,
               "unit_cost": 2, "selling_price": 10, "lead_time": 2,
               "moq": 5, "capacity": 7}
    result = optimise_portfolio([product], opening_cash=100)
    assert result["allocation"][0]["recommended_order"] in (0, 5, 6, 7)
    assert result["allocation"][0]["recommended_order"] <= 7
    too_little_cash = optimise_portfolio([product], opening_cash=8)
    assert too_little_cash["allocation"][0]["recommended_order"] == 0


def test_supplier_assumptions_are_validated():
    product = {"product": "A", "unit_cost": 2, "selling_price": 8,
               "supplier_reliability": 1.2}
    with pytest.raises(ValueError):
        optimise_portfolio([product], opening_cash=100)
    product["supplier_reliability"] = 0.9
    product["moq"] = 0
    with pytest.raises(ValueError):
        optimise_portfolio([product], opening_cash=100)


def test_service_level_target_is_mixture_quantile_and_reports_funding_gap():
    product = {
        "product": "A", "daily_mean": 5, "daily_variance": 8,
        "unit_cost": 2, "selling_price": 100, "lead_time": 3,
        "on_hand": 2, "target_service_level": 0.95,
    }
    funded = optimise_portfolio([product], opening_cash=1000)
    row = funded["allocation"][0]
    assert row["target_inventory_position"] >= row["opening_inventory"]
    assert row["order_quantity_to_target_service_level"] == (
        row["target_inventory_position"] - int(row["opening_inventory"])
    )
    assert row["achieved_modelled_service_level"] >= 0.95 - 1e-9
    assert row["service_level_shortfall"] == pytest.approx(0.0)

    constrained = optimise_portfolio([product], opening_cash=2)
    limited = constrained["allocation"][0]
    assert limited["recommended_order"] <= limited["order_quantity_to_target_service_level"]
    assert limited["service_level_shortfall"] > 0


def test_service_level_quantile_accounts_for_supplier_delay_mixture():
    base = {
        "product": "A", "daily_mean": 4, "daily_variance": 7,
        "unit_cost": 2, "selling_price": 10, "lead_time": 2,
        "target_service_level": 0.95, "delay_days": 4,
    }
    on_time = optimise_portfolio([{**base, "supplier_reliability": 1.0}], opening_cash=0)
    uncertain = optimise_portfolio([{**base, "supplier_reliability": 0.5}], opening_cash=0)
    assert (uncertain["allocation"][0]["target_inventory_position"]
            > on_time["allocation"][0]["target_inventory_position"])


def test_service_level_domain_is_validated():
    with pytest.raises(ValueError):
        optimise_portfolio([{"product": "A", "unit_cost": 2,
                             "target_service_level": 1.0}], opening_cash=100)


def test_portfolio_output_preserves_supplier_name_for_order_drafts():
    result = optimise_portfolio([{
        "product": "SKU-1", "supplier_name": "Northwind Supplies",
        "daily_mean": 4, "daily_variance": 4, "unit_cost": 2,
        "selling_price": 10, "lead_time": 2,
    }], opening_cash=20)
    assert result["allocation"][0]["supplier_name"] == "Northwind Supplies"


def test_confirmed_inbound_due_within_lead_time_reduces_order_to_target():
    base = {
        "product": "A", "daily_mean": 5, "daily_variance": 7,
        "unit_cost": 2, "selling_price": 10, "lead_time": 3,
        "on_hand": 2, "target_service_level": 0.95,
    }
    no_pipeline = optimise_portfolio([{**base, "inbound_units": 0}], opening_cash=0)["allocation"][0]
    eligible = optimise_portfolio([{
        **base, "inbound_units": 8, "inbound_due_days": 2
    }], opening_cash=0)["allocation"][0]
    assert eligible["eligible_inbound_units"] == 8
    assert eligible["available_inventory_for_replenishment"] == 10
    assert eligible["order_quantity_to_target_service_level"] == max(
        0, no_pipeline["order_quantity_to_target_service_level"] - 8
    )
    assert eligible["estimated_lead_time_stockout_probability"] < no_pipeline["estimated_lead_time_stockout_probability"]


def test_inbound_due_after_baseline_lead_time_is_not_counted():
    product = {
        "product": "A", "daily_mean": 5, "daily_variance": 7,
        "unit_cost": 2, "selling_price": 10, "lead_time": 3,
        "on_hand": 2, "inbound_units": 8, "inbound_due_days": 4,
    }
    result = optimise_portfolio([product], opening_cash=0)["allocation"][0]
    assert result["eligible_inbound_units"] == 0
    assert result["available_inventory_for_replenishment"] == 2


def test_inbound_pipeline_inputs_are_validated():
    with pytest.raises(ValueError):
        optimise_portfolio([{"product": "A", "unit_cost": 2,
                             "inbound_units": -1}], opening_cash=10)
    with pytest.raises(ValueError):
        optimise_portfolio([{"product": "A", "unit_cost": 2,
                             "inbound_due_days": 1.5}], opening_cash=10)


def test_portfolio_api_accepts_inbound_pipeline_and_preserves_supplier_for_po_workbench():
    import json
    from datetime import date, timedelta
    from fastapi.testclient import TestClient
    from backend.main import app

    rows = ["date,sku,quantity"]
    start = date(2026, 1, 1)
    for day in range(14):
        rows.append(f"{start + timedelta(days=day)},SKU-1,{day % 4 + 1}")
    assumptions = [{
        "product": "SKU-1", "supplier_name": "Northwind Supplies",
        "unit_cost": 2, "selling_price": 10, "on_hand": 2,
        "inbound_units": 6, "inbound_due_days": 2, "lead_time": 3,
        "supplier_reliability": 0.95, "delay_days": 2,
        "moq": 1, "capacity": 100, "target_service_level": 0.95,
    }]
    response = TestClient(app).post(
        "/api/portfolio-optimise",
        files={"file": ("sales.csv", "\n".join(rows), "text/csv")},
        data={
            "date_column": "date", "product_column": "sku",
            "quantity_column": "quantity", "opening_cash": "0",
            "assumptions_json": json.dumps(assumptions),
        },
    )
    assert response.status_code == 200, response.text
    row = response.json()["allocation"][0]
    assert row["supplier_name"] == "Northwind Supplies"
    assert row["eligible_inbound_units"] == 6
    assert row["available_inventory_for_replenishment"] == 8
    assert "single full inbound receipt" in response.json()["inventory_pipeline_note"]
    assert "newly recommended order is excluded" in response.json()["inventory_pipeline_note"]



def test_portfolio_rejects_invalid_allocation_search_limits_and_boolean_cash():
    product = {"product": "A", "unit_cost": 2, "daily_mean": 4,
               "daily_variance": 4, "selling_price": 8}
    for limit in (0, -1, 1.5, True, float("nan"), float("inf")):
        with pytest.raises(ValueError):
            optimise_portfolio([product], opening_cash=100,
                               max_units_per_product=limit)
    for limit in (0, -1, 1.5, True, float("nan"), float("inf"), 5001):
        with pytest.raises(ValueError):
            optimise_portfolio([product], opening_cash=100,
                               max_total_units=limit)
    with pytest.raises(ValueError):
        optimise_portfolio([product], opening_cash=True)



def test_zero_delay_supplier_with_zero_reliability_has_valid_baseline_distribution():
    product = {
        "product": "A", "daily_mean": 5, "daily_variance": 8,
        "unit_cost": 2, "selling_price": 10, "lead_time": 3,
        "supplier_reliability": 0.0, "delay_days": 0,
        "target_service_level": 0.95,
    }
    result = optimise_portfolio([product], opening_cash=0)
    row = result["allocation"][0]
    assert row["target_inventory_position"] >= 0
    assert 0 <= row["estimated_lead_time_stockout_probability"] <= 1
    assert row["achieved_modelled_service_level"] == pytest.approx(
        1 - row["estimated_lead_time_stockout_probability"]
    )


@pytest.mark.parametrize("field,value", [
    ("daily_mean", True), ("daily_variance", False), ("unit_cost", True),
    ("supplier_reliability", True), ("target_service_level", False),
    ("lead_time", True), ("moq", False), ("capacity", True),
])
def test_portfolio_rejects_boolean_product_assumptions(field, value):
    product = {
        "product": "A", "daily_mean": 4, "daily_variance": 4,
        "unit_cost": 2, "selling_price": 8, "lead_time": 2,
    }
    product[field] = value
    with pytest.raises(ValueError):
        optimise_portfolio([product], opening_cash=100)


def test_portfolio_rejects_non_object_product_and_fractional_inventory_units():
    with pytest.raises(ValueError):
        optimise_portfolio([None], opening_cash=100)
    product = {
        "product": "A", "daily_mean": 4, "daily_variance": 4,
        "unit_cost": 2, "selling_price": 8, "on_hand": 1.5,
    }
    with pytest.raises(ValueError):
        optimise_portfolio([product], opening_cash=100)



def test_portfolio_rejects_unparseable_global_controls_and_inconsistent_demand_moments():
    product = {"product": "A", "daily_mean": 4, "daily_variance": 4,
               "unit_cost": 2, "selling_price": 8}
    with pytest.raises(ValueError):
        optimise_portfolio([product], opening_cash="not-cash")
    with pytest.raises(ValueError):
        optimise_portfolio([product], opening_cash=100, max_total_units="many")
    inconsistent = {**product, "daily_mean": 0, "daily_variance": 2}
    with pytest.raises(ValueError):
        optimise_portfolio([inconsistent], opening_cash=100)


def test_greedy_allocator_is_benchmarked_against_exact_small_case():
    """Document a small knapsack case where the production heuristic is not optimal.

    Three products each have capacity one. The greedy value/cash ratio picks A,
    but the exact feasible combination B+C has the larger total contribution.
    """
    products = [
        {"product": "A", "daily_mean": 20, "daily_variance": 20,
         "unit_cost": 6, "selling_price": 18, "lead_time": 1,
         "capacity": 1, "moq": 1},
        {"product": "B", "daily_mean": 20, "daily_variance": 20,
         "unit_cost": 5, "selling_price": 14, "lead_time": 1,
         "capacity": 1, "moq": 1},
        {"product": "C", "daily_mean": 20, "daily_variance": 20,
         "unit_cost": 5, "selling_price": 14, "lead_time": 1,
         "capacity": 1, "moq": 1},
    ]
    result = optimise_portfolio(products, opening_cash=10)
    chosen = {row["product"] for row in result["allocation"]
              if row["recommended_order"] > 0}

    # Exact enumeration of the eight 0/1 allocations under the same $10 budget.
    # With demand mean 20, each unit's sell probability is 1 - exp(-20).
    import math
    sell_probability = 1 - math.exp(-20)
    contribution_a = 18 * sell_probability - 6
    contribution_b = 14 * sell_probability - 5
    exact_best_value = contribution_b + contribution_b

    assert chosen == {"A"}  # current greedy heuristic
    assert result["portfolio_expected_marginal_contribution"] == pytest.approx(contribution_a)
    assert exact_best_value > result["portfolio_expected_marginal_contribution"]



def test_lead_time_risk_counts_inbound_only_from_its_receipt_day():
    base = {
        "product": "A", "daily_mean": 5, "daily_variance": 5,
        "unit_cost": 2, "selling_price": 10, "lead_time": 2,
        "on_hand": 0, "target_service_level": 0.95,
    }
    no_receipt = optimise_portfolio([{**base, "inbound_units": 0}], opening_cash=0)["allocation"][0]
    receipt_at_start = optimise_portfolio([{
        **base, "inbound_units": 10, "inbound_due_days": 0
    }], opening_cash=0)["allocation"][0]
    receipt_after_one_day = optimise_portfolio([{
        **base, "inbound_units": 10, "inbound_due_days": 1
    }], opening_cash=0)["allocation"][0]
    receipt_at_horizon = optimise_portfolio([{
        **base, "inbound_units": 10, "inbound_due_days": 2
    }], opening_cash=0)["allocation"][0]

    assert receipt_at_start["estimated_lead_time_stockout_probability"] < no_receipt["estimated_lead_time_stockout_probability"]
    assert receipt_after_one_day["estimated_lead_time_stockout_probability"] > receipt_at_start["estimated_lead_time_stockout_probability"]
    assert receipt_at_horizon["estimated_lead_time_stockout_probability"] == pytest.approx(
        no_receipt["estimated_lead_time_stockout_probability"]
    )


def test_new_recommended_order_does_not_reduce_stockout_risk_before_it_arrives():
    product = {
        "product": "A", "daily_mean": 5, "daily_variance": 5,
        "unit_cost": 2, "selling_price": 100, "lead_time": 3,
        "on_hand": 0, "target_service_level": 0.95,
    }
    unfunded = optimise_portfolio([product], opening_cash=0)["allocation"][0]
    funded = optimise_portfolio([product], opening_cash=500)["allocation"][0]
    assert funded["recommended_order"] > unfunded["recommended_order"]
    assert funded["estimated_lead_time_stockout_probability"] == pytest.approx(
        unfunded["estimated_lead_time_stockout_probability"]
    )
    assert "new recommendation is excluded" in funded["stockout_probability_basis"]


def test_delayed_supplier_scenario_extends_timed_inbound_exposure():
    product = {
        "product": "A", "daily_mean": 4, "daily_variance": 4,
        "unit_cost": 2, "selling_price": 10, "lead_time": 2,
        "on_hand": 3, "inbound_units": 5, "inbound_due_days": 3,
        "supplier_reliability": 0.5, "delay_days": 3,
    }
    mixed = optimise_portfolio([product], opening_cash=0)["allocation"][0]
    reliable = optimise_portfolio([{
        **product, "supplier_reliability": 1.0
    }], opening_cash=0)["allocation"][0]
    assert mixed["estimated_lead_time_stockout_probability"] > reliable["estimated_lead_time_stockout_probability"]
