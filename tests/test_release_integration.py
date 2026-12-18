"""End-to-end API and frontend contract checks for the research workspace."""
import hashlib
import io
import json
import zipfile
from datetime import date, timedelta
from pathlib import Path

from fastapi.testclient import TestClient

from backend.main import app


ROOT = Path(__file__).resolve().parents[1]
client = TestClient(app)


def sales_csv(days=30):
    start = date(2025, 1, 1)
    rows = ["date,sku,quantity"]
    for index in range(days):
        rows.append(f"{start + timedelta(days=index)},SKU-A,{index % 5 + 1}")
    return "\n".join(rows)


def test_health_and_openapi_expose_research_workspace_contract():
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.json()["service"] == "inventra-api"
    assert "commit" in response.json() and "ref" in response.json()
    schema = client.get("/api/openapi.json").json()
    expected = {
        "/api/inspect", "/api/analyze", "/api/demand-calibration",
        "/api/dynamic-experiment", "/api/dynamic-stress-test",
        "/api/dynamic-regime-experiment", "/api/dynamic-sensitivity",
        "/api/dynamic-model-robustness", "/api/portfolio-optimise",
        "/api/supplier-performance", "/api/research-package",
    }
    assert expected <= set(schema["paths"])


def test_inspect_and_calibration_upload_round_trip():
    csv = sales_csv(30)
    inspected = client.post(
        "/api/inspect",
        files={"file": ("sales.csv", csv, "text/csv")},
    )
    assert inspected.status_code == 200, inspected.text
    assert inspected.json()["rows"] == 30
    calibrated = client.post(
        "/api/demand-calibration",
        files={"file": ("sales.csv", csv, "text/csv")},
        data={"date_column": "date", "demand_column": "quantity",
              "sku_column": "sku", "sku_value": "SKU-A",
              "train_fraction": "0.8"},
    )
    assert calibrated.status_code == 200, calibrated.text
    result = calibrated.json()
    assert result["calendar_days"] == 30
    assert result["training"]["days"] == 24
    assert result["test"]["days"] == 6
    assert result["forecast_predictions"]
    assert result["limitations"]


def test_calibration_rejects_ambiguous_column_mapping():
    response = client.post(
        "/api/demand-calibration",
        files={"file": ("sales.csv", sales_csv(), "text/csv")},
        data={"date_column": "date", "demand_column": "date"},
    )
    assert response.status_code == 400
    assert "different" in response.json()["detail"]


def test_supplier_endpoint_returns_shrunk_metrics_and_exclusions():
    csv = (
        "vendor,ordered,promised,received\n"
        "A,2026-01-01,2026-01-04,2026-01-03\n"
        "A,2026-01-10,2026-01-13,2026-01-15\n"
        "B,2026-01-01,2026-01-03,2026-01-06\n"
        "B,2026-01-05,2026-01-08,invalid\n"
    )
    response = client.post(
        "/api/supplier-performance",
        files={"file": ("orders.csv", csv, "text/csv")},
        data={"supplier_column": "vendor", "order_date_column": "ordered",
              "promised_date_column": "promised", "received_date_column": "received"},
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["valid_completed_orders"] == 3
    assert payload["excluded_records"] == 1
    assert {row["supplier"] for row in payload["suppliers"]} == {"A", "B"}


def test_portfolio_endpoint_handles_zero_delay_zero_reliability_edge_case():
    assumptions = [{
        "product": "SKU-A", "unit_cost": 2, "selling_price": 8,
        "on_hand": 1, "inbound_units": 0, "lead_time": 2,
        "supplier_reliability": 0, "delay_days": 0,
        "moq": 1, "capacity": 20, "target_service_level": 0.9,
    }]
    response = client.post(
        "/api/portfolio-optimise",
        files={"file": ("sales.csv", sales_csv(30), "text/csv")},
        data={"date_column": "date", "product_column": "sku",
              "quantity_column": "quantity", "opening_cash": "100",
              "assumptions_json": json.dumps(assumptions)},
    )
    assert response.status_code == 200, response.text
    row = response.json()["allocation"][0]
    assert row["target_inventory_position"] >= 0
    assert 0 <= row["estimated_lead_time_stockout_probability"] <= 1


def test_research_package_exports_ledger_and_verifiable_file_hashes():
    ledger = [{
        "kind": "Policy comparison",
        "timestamp": "2026-12-17T12:00:00.000Z",
        "configuration": {"seed": 42, "replications": 2},
        "reproducibility": {"pairing_unit": "replication"},
        "result": {"policy_summary": [{"policy": "control"}]},
        "replication_results": [
            {"replication": 0, "policy": "No paid information", "terminal_wealth": 10},
            {"replication": 0, "policy": "Information enabled", "terminal_wealth": 12},
        ],
    }]
    response = client.post(
        "/api/research-package",
        data={"ledger_json": json.dumps(ledger)},
    )
    assert response.status_code == 200, response.text
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        names = set(archive.namelist())
        assert {"experiment_ledger.json", "experiment_index.csv",
                "replication_results.csv", "paired_policy_differences.csv",
                "manifest.json"} <= names
        manifest = json.loads(archive.read("manifest.json"))
        for filename, metadata in manifest["files"].items():
            assert hashlib.sha256(archive.read(filename)).hexdigest() == metadata["sha256"]
        paired = archive.read("paired_policy_differences.csv").decode()
        assert "terminal_wealth_difference_enabled_minus_control" in paired


def test_frontend_research_lab_is_wired_to_api_and_research_exports():
    lab = (ROOT / "web" / "app" / "dynamic-lab" / "page.tsx").read_text()
    workspace = (ROOT / "web" / "app" / "workspace" / "page.tsx").read_text()
    for route in (
        "/demand-calibration", "/dynamic-experiment", "/dynamic-stress-test",
        "/dynamic-regime-experiment", "/dynamic-model-robustness",
        "/dynamic-sensitivity", "/research-package",
    ):
        assert route in lab
    for feature in (
        "downloadResearchPackage", "downloadReplications",
        "downloadSensitivityReplications", "downloadRobustnessReplications",
        "importHistory", "inventra-experiment-ledger",
    ):
        assert feature in lab
    assert "/dynamic-lab" in workspace
    assert "/portfolio-lab" in workspace
    assert "/supplier-intelligence" in workspace



def test_sales_analysis_and_portfolio_reject_reused_mapping_columns():
    csv = sales_csv(30)
    analysis = client.post(
        "/api/analyze",
        files={"file": ("sales.csv", csv, "text/csv")},
        data={"date_column": "date", "product_column": "date",
              "quantity_column": "quantity", "selected_product": "SKU-A"},
    )
    assert analysis.status_code == 400
    assert "different" in analysis.json()["detail"]

    portfolio = client.post(
        "/api/portfolio-optimise",
        files={"file": ("sales.csv", csv, "text/csv")},
        data={"date_column": "date", "product_column": "sku",
              "quantity_column": "sku", "opening_cash": "100",
              "assumptions_json": json.dumps([{"product": "SKU-A", "unit_cost": 2}])},
    )
    assert portfolio.status_code == 400
    assert "different" in portfolio.json()["detail"]


def test_research_package_rejects_non_object_ledger_records():
    response = client.post(
        "/api/research-package",
        data={"ledger_json": json.dumps([{"kind": "valid"}, "not-an-object"])},
    )
    assert response.status_code == 400
    assert "JSON object" in response.json()["detail"]


def test_frontend_exposes_calibration_split_and_all_research_exports():
    lab = (ROOT / "web" / "app" / "dynamic-lab" / "page.tsx").read_text()
    for feature in (
        "calibrationTrainFraction", "downloadStressSummary",
        "downloadLedgerSummary", "inventra-stress-scenario-summary.csv",
        "inventra-experiment-index.csv",
    ):
        assert feature in lab



def test_multi_sku_forecast_rejects_reused_mapping_columns():
    response = client.post(
        "/api/analyze-multiple",
        files={"file": ("sales.csv", sales_csv(30), "text/csv")},
        data={"date_column": "date", "product_column": "date",
              "quantity_column": "quantity", "max_products": "2"},
    )
    assert response.status_code == 400
    assert "different" in response.json()["detail"]


def test_inspect_does_not_echo_raw_uploaded_rows():
    response = client.post(
        "/api/inspect",
        files={"file": ("sales.csv", sales_csv(30), "text/csv")},
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["rows"] == 30
    assert payload["columns"] == ["date", "sku", "quantity"]
    assert "preview" not in payload
    assert payload["products"] == ["SKU-A"]
    assert "2025-01-01" not in json.dumps(payload)


def test_workspace_displays_persistent_prototype_data_safety_notice():
    workspace = (ROOT / "web" / "app" / "workspace" / "page.tsx").read_text()
    assert "Research prototype data safety notice" in workspace
    assert "Do not upload personal, confidential or payment data" in workspace
    assert "Outputs are estimates, not purchasing instructions" in workspace
