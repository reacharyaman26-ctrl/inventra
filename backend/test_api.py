from datetime import date, timedelta
import gzip
from io import StringIO

import pandas as pd
from fastapi.testclient import TestClient

from backend.main import app

client = TestClient(app)


def sales_csv(days: int = 64) -> bytes:
    start = date(2024, 1, 1)
    rows = ["Date,SKU,Qty"]
    for i in range(days):
        # Positive transactions only; the API inserts zero-sales calendar days.
        qty = 10 + (i % 7) * 3 + (25 if i > 45 else 0)
        rows.append(f"{start + timedelta(days=i)},SKU-A,{qty}")
    return ("\n".join(rows)).encode()


def mapping_fields():
    return {
        "date_column": "Date",
        "product_column": "SKU",
        "quantity_column": "Qty",
        "selected_product": "SKU-A",
    }


def test_health():
    docs = client.get("/api/docs")
    assert docs.status_code == 200
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_inspect_csv():
    response = client.post(
        "/api/inspect",
        files={"file": ("sales.csv", sales_csv(), "text/csv")},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["rows"] == 64
    assert body["suggested"]["date"] == "Date"
    assert "SKU-A" in body["products"]


def test_inspect_gzipped_csv():
    compressed = gzip.compress(sales_csv())
    response = client.post(
        "/api/inspect",
        files={"file": ("sales.csv.gz", compressed, "application/gzip")},
    )
    assert response.status_code == 200
    assert response.json()["rows"] == 64


def test_analyze_uses_rolling_origin_models():
    response = client.post(
        "/api/analyze",
        data=mapping_fields(),
        files={"file": ("sales.csv", sales_csv(), "text/csv")},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["metrics"]["observations"] == 64
    assert len(body["forecast_metrics"]) == 8
    assert body["validation"]["origins"] > 0
    assert body["metrics"]["capital"] is None
    holdout = body["final_holdout"]
    assert holdout["available"] is True
    assert holdout["training_observations"] + holdout["validation_observations"] + holdout["holdout_observations"] == 64
    assert len(holdout["predictions"]) == holdout["holdout_observations"]
    assert holdout["selected_method"] in {row["Method"] for row in holdout["validation_method_scores"]}
    assert all(row["Training observations"] >= 51 for row in holdout["predictions"])


def test_optimise_selects_on_validation_and_reports_final_holdout():
    data = {
        **mapping_fields(),
        "opening_cash": "10000",
        "opening_inventory": "0",
        "unit_cost": "2",
        "selling_price": "5",
        "daily_holding_cost": "0.01",
        "lead_time": "2",
        "service_target": "80",
    }
    response = client.post(
        "/api/optimise",
        data=data,
        files={"file": ("sales.csv", sales_csv(), "text/csv")},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["evaluation_design"]["development_days"] == 38
    assert body["evaluation_design"]["validation_days"] == 13
    assert body["evaluation_design"]["final_holdout_days"] == 13
    assert body["selected_policy"]["method"]
    assert 0 <= body["final_holdout"]["fill_rate"] <= 100
    assert "not observed business savings" in body["warning"]


def test_capital_intelligence_returns_bayesian_outputs():
    data = {
        **mapping_fields(),
        "lead_time": "3",
        "service_level": "0.9",
        "underage_cost": "5",
        "overage_cost": "1",
        "information_cost": "10",
    }
    response = client.post(
        "/api/capital-intelligence",
        data=data,
        files={"file": ("sales.csv", sales_csv(), "text/csv")},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["bayesian_reorder"]["reorder_point"] >= 0
    assert "net_value_of_information" in body["value_of_information"]
    assert len(body["assumptions"]) >= 3


def test_analyze_excludes_non_finite_quantities():
    csv = sales_csv().decode() + (
        "\n2024-03-05,SKU-A,inf"
        "\n2024-03-06,SKU-A,-inf"
        "\n2024-03-07,SKU-A,nan"
    )
    response = client.post(
        "/api/analyze",
        data=mapping_fields(),
        files={"file": ("sales.csv", csv.encode(), "text/csv")},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["data_quality"]["input_rows"] == 67
    assert body["data_quality"]["valid_selected_sku_rows"] == 64
    assert body["data_quality"]["excluded_rows"] == 3
    assert body["metrics"]["units"] == sum(
        10 + (index % 7) * 3 + (25 if index > 45 else 0)
        for index in range(64)
    )


def test_analyze_multiple_excludes_non_finite_quantities():
    start = date(2024, 1, 1)
    valid_second_sku = "\n".join(
        f"{start + timedelta(days=i)},SKU-B,{5 + (i % 4)}"
        for i in range(30)
    )
    csv = sales_csv().decode() + "\n" + valid_second_sku + (
        "\n2024-03-05,SKU-B,inf"
        "\n2024-03-06,SKU-B,-inf"
        "\n2024-03-07,SKU-B,nan"
    )
    response = client.post(
        "/api/analyze-multiple",
        data={"date_column": "Date", "product_column": "SKU",
              "quantity_column": "Qty", "max_products": "2"},
        files={"file": ("sales.csv", csv.encode(), "text/csv")},
    )
    assert response.status_code == 200, response.text
    summary = {row["SKU"]: row for row in response.json()["sku_summary"]}
    assert set(summary) == {"SKU-A", "SKU-B"}
    assert summary["SKU-B"]["Observations"] == 30
    assert summary["SKU-B"]["Total units"] == sum(5 + (i % 4) for i in range(30))


def test_portfolio_excludes_non_finite_quantities():
    csv = sales_csv().decode() + (
        "\n2024-03-05,SKU-A,inf"
        "\n2024-03-06,SKU-A,-inf"
        "\n2024-03-07,SKU-A,nan"
    )
    response = client.post(
        "/api/portfolio-optimise",
        data={"date_column": "Date", "product_column": "SKU",
              "quantity_column": "Qty", "opening_cash": "1000",
              "assumptions_json": '[{"product":"SKU-A","unit_cost":1,"selling_price":2}]'},
        files={"file": ("sales.csv", csv.encode(), "text/csv")},
    )
    assert response.status_code == 200, response.text
    assert response.json()["data_diagnostics"][0]["observations"] == 64
