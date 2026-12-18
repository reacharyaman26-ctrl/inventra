"""Repeatable production/preview smoke checks using synthetic sales data.

Run with:
  INVENTRA_BASE_URL=https://... python scripts/launch_smoke.py
Optional:
  INVENTRA_EXPECTED_COMMIT=<full-git-sha>
"""
from __future__ import annotations

import csv
import datetime as dt
import io
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid
import zipfile

BASE_URL = os.getenv(
    "INVENTRA_BASE_URL", "https://inventra-beta-seven.vercel.app"
).rstrip("/")
EXPECTED_COMMIT = os.getenv("INVENTRA_EXPECTED_COMMIT")

ROUTES = (
    "/", "/product", "/workspace", "/scenario-lab", "/portfolio-lab",
    "/dynamic-lab", "/supplier-intelligence", "/research", "/pricing",
    "/faq", "/contact", "/privacy", "/terms", "/sitemap.xml",
    "/robots.txt", "/api/health", "/api/docs", "/api/openapi.json",
)


def request(
    path: str,
    data: bytes | None = None,
    content_type: str | None = None,
    expected_status: int = 200,
):
    headers = {"User-Agent": "INVENTRA-launch-smoke/1.0"}
    if content_type:
        headers["Content-Type"] = content_type
    req = urllib.request.Request(BASE_URL + path, data=data, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=45) as response:
            body = response.read()
            if response.status != expected_status:
                raise RuntimeError(
                    f"{path}: expected HTTP {expected_status}, got {response.status}"
                )
            return body
    except urllib.error.HTTPError as exc:
        body = exc.read()
        if exc.code == expected_status:
            return body
        detail = body[:500].decode("utf-8", errors="replace")
        raise RuntimeError(f"{path}: expected HTTP {expected_status}, got {exc.code}: {detail}") from exc


def multipart(fields: dict[str, str], filename: str, content: bytes):
    boundary = "----INVENTRA" + uuid.uuid4().hex
    chunks: list[bytes] = []
    for key, value in fields.items():
        chunks.extend([
            f"--{boundary}\r\n".encode(),
            f'Content-Disposition: form-data; name="{key}"\r\n\r\n'.encode(),
            value.encode(),
            b"\r\n",
        ])
    chunks.extend([
        f"--{boundary}\r\n".encode(),
        f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'.encode(),
        b"Content-Type: text/csv\r\n\r\n",
        content,
        b"\r\n",
        f"--{boundary}--\r\n".encode(),
    ])
    return b"".join(chunks), f"multipart/form-data; boundary={boundary}"


def main():
    print(f"Checking INVENTRA at {BASE_URL}")
    for route in ROUTES:
        request(route)
        print(f"PASS GET {route}")

    health = json.loads(request("/api/health"))
    if health.get("status") != "ok" or health.get("service") != "inventra-api":
        raise RuntimeError(f"Unexpected health payload: {health}")
    if EXPECTED_COMMIT and health.get("commit") != EXPECTED_COMMIT:
        raise RuntimeError(
            f"Wrong production commit: expected {EXPECTED_COMMIT}, got {health.get('commit')}"
        )
    print(f"PASS health commit={health.get('commit')}")

    start = dt.date(2026, 1, 1)
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["date", "sku", "quantity"])
    for index in range(100):
        quantity = max(0, round(18 + 4 * ((index % 7) - 3) + (8 if index > 70 else 0)))
        writer.writerow([(start + dt.timedelta(days=index)).isoformat(), "SKU-SMOKE", quantity])
    csv_bytes = output.getvalue().encode("utf-8")

    inspect_body, inspect_type = multipart({}, "inventra-smoke.csv", csv_bytes)
    inspected = json.loads(request("/api/inspect", inspect_body, inspect_type))
    if inspected.get("rows") != 100 or inspected.get("suggested", {}).get("product") != "sku":
        raise RuntimeError(f"Unexpected inspect response: {inspected}")
    if "preview" in inspected:
        raise RuntimeError("Inspect response unexpectedly includes raw uploaded-row previews.")
    print("PASS POST /api/inspect (schema only; no raw-row preview)")

    fields = {
        "date_column": "date",
        "product_column": "sku",
        "quantity_column": "quantity",
        "selected_product": "SKU-SMOKE",
    }
    analyze_body, analyze_type = multipart(fields, "inventra-smoke.csv", csv_bytes)
    analyzed = json.loads(request("/api/analyze", analyze_body, analyze_type))
    metrics = analyzed.get("forecast_metrics") or []
    if len(metrics) < 8 or not analyzed.get("final_holdout"):
        raise RuntimeError(
            "Analysis did not return the expected forecast benchmark and final holdout."
        )
    print(f"PASS POST /api/analyze ({len(metrics)} forecast methods; final holdout present)")

    invalid_fields = {
        "date_column": "date",
        "product_column": "date",
        "quantity_column": "quantity",
        "selected_product": "SKU-SMOKE",
    }
    invalid_body, invalid_type = multipart(invalid_fields, "inventra-smoke.csv", csv_bytes)
    error_payload = json.loads(
        request("/api/analyze", invalid_body, invalid_type, expected_status=400)
    )
    if "detail" not in error_payload:
        raise RuntimeError(f"Unexpected validation error payload: {error_payload}")
    print("PASS POST /api/analyze rejects duplicate field mappings (HTTP 400)")

    dynamic_fields = {"replications": "4", "seed": "17", "horizon": "20"}
    dynamic_body = urllib.parse.urlencode(dynamic_fields).encode("utf-8")
    dynamic_result = json.loads(request(
        "/api/dynamic-experiment",
        dynamic_body,
        "application/x-www-form-urlencoded",
    ))
    replication_rows = dynamic_result.get("replication_results") or []
    policies = {row.get("policy") for row in replication_rows}
    if len(replication_rows) != 8 or policies != {
        "Information enabled", "No paid information"
    }:
        raise RuntimeError("Dynamic experiment did not return four paired replications.")
    print("PASS POST /api/dynamic-experiment (four paired replications)")

    ledger = [{
        "kind": "dynamic-smoke",
        "configuration": dynamic_result.get("configuration", {}),
        "result": {"replication_results": replication_rows},
        "reproducibility": dynamic_result.get("reproducibility", {}),
    }]
    package_body = urllib.parse.urlencode({
        "ledger_json": json.dumps(ledger)
    }).encode("utf-8")
    package = request(
        "/api/research-package",
        package_body,
        "application/x-www-form-urlencoded",
    )
    with zipfile.ZipFile(io.BytesIO(package)) as archive:
        names = set(archive.namelist())
        required_files = {
            "manifest.json", "experiment_ledger.json",
            "replication_results.csv", "paired_policy_differences.csv",
        }
        if not required_files.issubset(names):
            raise RuntimeError(f"Research package is missing files: {required_files - names}")
        manifest = json.loads(archive.read("manifest.json"))
        if manifest.get("replication_row_count") != 8:
            raise RuntimeError(f"Unexpected replication count in manifest: {manifest}")
        if manifest.get("paired_policy_difference_row_count") != 4:
            raise RuntimeError(f"Unexpected paired-row count in manifest: {manifest}")
    print("PASS POST /api/research-package (manifest and paired export verified)")

    multi_output = io.StringIO()
    multi_writer = csv.writer(multi_output)
    multi_writer.writerow(["date", "sku", "quantity"])
    for sku, offset in (("SKU-A", 0), ("SKU-B", 4), ("SKU-C", 8)):
        for index in range(100):
            quantity = max(
                0,
                round(16 + offset + 3 * ((index % 7) - 3) + (5 if index >= 70 else 0)),
            )
            multi_writer.writerow([
                (start + dt.timedelta(days=index)).isoformat(), sku, quantity
            ])
    multi_csv = multi_output.getvalue().encode("utf-8")
    multi_fields = {
        "date_column": "date",
        "product_column": "sku",
        "quantity_column": "quantity",
        "max_products": "3",
    }
    multi_body, multi_type = multipart(multi_fields, "inventra-multi-sku-smoke.csv", multi_csv)
    multi_result = json.loads(request("/api/analyze-multiple", multi_body, multi_type))
    sku_summary = multi_result.get("sku_summary") or []
    if len(sku_summary) != 3:
        raise RuntimeError(f"Cross-SKU analysis did not return three SKU summaries: {multi_result}")
    print("PASS POST /api/analyze-multiple (three synthetic SKUs)")

    calibration_fields = {
        "date_column": "date",
        "demand_column": "quantity",
        "train_fraction": "0.8",
    }
    calibration_body, calibration_type = multipart(
        calibration_fields, "inventra-calibration-smoke.csv", multi_csv
    )
    calibration = json.loads(
        request("/api/demand-calibration", calibration_body, calibration_type)
    )
    if not calibration.get("training") or not calibration.get("test") or not calibration.get("forecast_metrics"):
        raise RuntimeError(f"Demand calibration response is incomplete: {calibration}")
    print("PASS POST /api/demand-calibration (chronological train/test split)")

    assumptions = [
        {
            "product": sku,
            "unit_cost": 3,
            "selling_price": 8,
            "on_hand": 2,
            "lead_time": 3,
            "supplier_reliability": 0.9,
            "delay_days": 2,
            "moq": 1,
            "capacity": 100,
            "target_service_level": 0.9,
            "holding_cost": 0.05,
            "salvage_value": 1,
        }
        for sku in ("SKU-A", "SKU-B", "SKU-C")
    ]
    portfolio_fields = {
        "date_column": "date",
        "product_column": "sku",
        "quantity_column": "quantity",
        "opening_cash": "1000",
        "assumptions_json": json.dumps(assumptions),
    }
    portfolio_body, portfolio_type = multipart(
        portfolio_fields, "inventra-portfolio-smoke.csv", multi_csv
    )
    portfolio = json.loads(
        request("/api/portfolio-optimise", portfolio_body, portfolio_type)
    )
    if len(portfolio.get("allocation") or []) != 3 or len(portfolio.get("capital_frontier") or []) != 5:
        raise RuntimeError("Portfolio API did not return three product allocations and five capital scenarios.")
    print("PASS POST /api/portfolio-optimise (three products and capital frontier)")

    supplier_output = io.StringIO()
    supplier_writer = csv.writer(supplier_output)
    supplier_writer.writerow([
        "supplier", "order_date", "promised_date", "received_date", "po_id"
    ])
    supplier_writer.writerows([
        ["Supplier A", "2026-01-01", "2026-01-05", "2026-01-05", "PO-1"],
        ["Supplier A", "2026-01-10", "2026-01-14", "2026-01-15", "PO-2"],
        ["Supplier B", "2026-01-03", "2026-01-08", "2026-01-07", "PO-3"],
        ["Supplier B", "bad-date", "2026-01-10", "2026-01-11", "PO-4"],
    ])
    supplier_fields = {
        "supplier_column": "supplier",
        "order_date_column": "order_date",
        "promised_date_column": "promised_date",
        "received_date_column": "received_date",
        "purchase_order_column": "po_id",
    }
    supplier_body, supplier_type = multipart(
        supplier_fields, "inventra-supplier-smoke.csv",
        supplier_output.getvalue().encode("utf-8"),
    )
    supplier = json.loads(
        request("/api/supplier-performance", supplier_body, supplier_type)
    )
    if supplier.get("valid_completed_orders") != 3:
        raise RuntimeError(f"Supplier API returned unexpected completed-order count: {supplier}")
    print("PASS POST /api/supplier-performance (invalid date excluded)")
    print("INVENTRA smoke checks passed.")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"FAIL: {error}", file=sys.stderr)
        sys.exit(1)
