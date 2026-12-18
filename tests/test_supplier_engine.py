import pandas as pd
import pytest
from supplier_engine import analyse_supplier_history


def sample():
    return pd.DataFrame({
        "Vendor": ["A", "A", "A", "B", "B"],
        "PO Date": ["2026-01-01", "2026-01-10", "2026-01-20", "2026-01-01", "2026-01-05"],
        "Promised": ["2026-01-04", "2026-01-13", "2026-01-23", "2026-01-03", "2026-01-08"],
        "Received": ["2026-01-03", "2026-01-15", "2026-01-22", "2026-01-06", "2026-01-07"],
    })


def test_supplier_metrics_and_shrunk_reliability():
    result = analyse_supplier_history(
        sample(), supplier_column="Vendor", order_date_column="PO Date",
        promised_date_column="Promised", received_date_column="Received")
    rows = {x["supplier"]: x for x in result["suppliers"]}
    assert rows["A"]["completed_orders"] == 3
    assert rows["A"]["on_time_orders"] == 2
    assert rows["A"]["late_orders"] == 1
    assert rows["A"]["posterior_on_time_reliability"] == pytest.approx((2 + 9) / 13)
    assert rows["A"]["mean_delay_if_late_days"] == pytest.approx(2)
    assert rows["B"]["observed_on_time_rate"] == pytest.approx(0.5)
    assert result["valid_completed_orders"] == 5


def test_invalid_or_missing_po_dates_are_excluded():
    data = sample()
    data.loc[0, "Received"] = "not a date"
    result = analyse_supplier_history(
        data, supplier_column="Vendor", order_date_column="PO Date",
        promised_date_column="Promised", received_date_column="Received")
    assert result["excluded_records"] == 1
    assert result["valid_completed_orders"] == 4


def test_rejects_missing_columns_and_empty_valid_data():
    with pytest.raises(ValueError):
        analyse_supplier_history(sample(), supplier_column="Missing",
            order_date_column="PO Date", promised_date_column="Promised",
            received_date_column="Received")
    data = sample().assign(Received="bad")
    with pytest.raises(ValueError):
        analyse_supplier_history(data, supplier_column="Vendor",
            order_date_column="PO Date", promised_date_column="Promised",
            received_date_column="Received")



@pytest.mark.parametrize("rate,strength", [
    (float("nan"), 10), (float("inf"), 10), (0.9, float("nan")),
    (0.9, float("inf")), (0.9, 0), (1.0, 10), (0.0, 10),
])
def test_supplier_prior_rejects_non_finite_or_out_of_domain_values(rate, strength):
    with pytest.raises(ValueError):
        analyse_supplier_history(
            sample(), supplier_column="Vendor", order_date_column="PO Date",
            promised_date_column="Promised", received_date_column="Received",
            prior_on_time_rate=rate, prior_strength=strength,
        )



def test_supplier_mapping_requires_distinct_non_empty_columns():
    with pytest.raises(ValueError):
        analyse_supplier_history(
            sample(), supplier_column="Vendor", order_date_column="PO Date",
            promised_date_column="PO Date", received_date_column="Received",
        )
    with pytest.raises(ValueError):
        analyse_supplier_history(
            sample(), supplier_column="", order_date_column="PO Date",
            promised_date_column="Promised", received_date_column="Received",
        )


def test_supplier_prior_rejects_boolean_values():
    for rate, strength in ((True, 10), (0.9, True)):
        with pytest.raises(ValueError):
            analyse_supplier_history(
                sample(), supplier_column="Vendor", order_date_column="PO Date",
                promised_date_column="Promised", received_date_column="Received",
                prior_on_time_rate=rate, prior_strength=strength,
            )


def test_supplier_reliability_extreme_samples_match_beta_binomial_benchmarks():
    data = pd.DataFrame({
        "Vendor": ["Perfect"] * 20 + ["Unreliable"] * 20,
        "Ordered": ["2026-01-01"] * 40,
        "Promised": ["2026-01-03"] * 40,
        "Received": (["2026-01-03"] * 20) + (["2026-01-04"] * 20),
    })
    result = analyse_supplier_history(
        data, supplier_column="Vendor", order_date_column="Ordered",
        promised_date_column="Promised", received_date_column="Received",
    )
    rows = {row["supplier"]: row for row in result["suppliers"]}
    assert rows["Perfect"]["observed_on_time_rate"] == pytest.approx(1.0)
    assert rows["Perfect"]["posterior_on_time_reliability"] == pytest.approx(29 / 30)
    assert rows["Unreliable"]["observed_on_time_rate"] == pytest.approx(0.0)
    assert rows["Unreliable"]["posterior_on_time_reliability"] == pytest.approx(9 / 30)
    assert rows["Perfect"]["sample_warning"] is None
    assert rows["Unreliable"]["sample_warning"] is None


def test_supplier_reliability_small_sample_is_prior_sensitive():
    data = pd.DataFrame({
        "Vendor": ["A"], "Ordered": ["2026-01-01"],
        "Promised": ["2026-01-03"], "Received": ["2026-01-03"],
    })
    common = dict(frame=data, supplier_column="Vendor", order_date_column="Ordered",
                  promised_date_column="Promised", received_date_column="Received")
    conservative = analyse_supplier_history(
        **common, prior_on_time_rate=0.70, prior_strength=10
    )["suppliers"][0]
    optimistic = analyse_supplier_history(
        **common, prior_on_time_rate=0.98, prior_strength=10
    )["suppliers"][0]
    assert conservative["posterior_on_time_reliability"] == pytest.approx(8 / 11)
    assert optimistic["posterior_on_time_reliability"] == pytest.approx(10.8 / 11)
    assert conservative["sample_warning"] is not None



def test_duplicate_purchase_order_rows_are_counted_once_when_identical():
    data = sample()
    data["PO ID"] = ["PO-1", "PO-2", "PO-3", "PO-4", "PO-5"]
    data = pd.concat([data, data.iloc[[1]]], ignore_index=True)
    data.loc[5, "PO ID"] = "PO-2"
    result = analyse_supplier_history(
        data, supplier_column="Vendor", order_date_column="PO Date",
        promised_date_column="Promised", received_date_column="Received",
        purchase_order_column="PO ID",
    )
    vendor_a = next(row for row in result["suppliers"] if row["supplier"] == "A")
    assert vendor_a["completed_orders"] == 3
    assert result["valid_completed_orders"] == 5
    assert result["duplicate_records_removed"] == 1
    assert result["excluded_records"] == 0


def test_conflicting_rows_with_same_purchase_order_id_are_rejected():
    data = sample()
    data["PO ID"] = ["PO-1", "PO-2", "PO-3", "PO-4", "PO-5"]
    duplicate = data.iloc[[1]].copy()
    duplicate.loc[:, "Received"] = "2026-01-16"
    duplicate.loc[:, "PO ID"] = "PO-2"
    data = pd.concat([data, duplicate], ignore_index=True)
    with pytest.raises(ValueError, match="Conflicting rows share a purchase-order identifier"):
        analyse_supplier_history(
            data, supplier_column="Vendor", order_date_column="PO Date",
            promised_date_column="Promised", received_date_column="Received",
            purchase_order_column="PO ID",
        )


def test_purchase_order_duplicate_check_requires_complete_unique_identifiers():
    data = sample()
    data["PO ID"] = ["PO-1", "PO-2", "", "PO-4", "PO-5"]
    with pytest.raises(ValueError, match="identifiers must be present"):
        analyse_supplier_history(
            data, supplier_column="Vendor", order_date_column="PO Date",
            promised_date_column="Promised", received_date_column="Received",
            purchase_order_column="PO ID",
        )
    with pytest.raises(ValueError, match="distinct columns"):
        analyse_supplier_history(
            sample(), supplier_column="Vendor", order_date_column="PO Date",
            promised_date_column="Promised", received_date_column="Received",
            purchase_order_column="Vendor",
        )
