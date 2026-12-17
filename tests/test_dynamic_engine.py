import pytest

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
