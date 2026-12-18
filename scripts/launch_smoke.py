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
import urllib.request
import uuid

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


def request(path: str, data: bytes | None = None, content_type: str | None = None):
    headers = {"User-Agent": "INVENTRA-launch-smoke/1.0"}
    if content_type:
        headers["Content-Type"] = content_type
    req = urllib.request.Request(BASE_URL + path, data=data, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=45) as response:
            body = response.read()
            if response.status != 200:
                raise RuntimeError(f"{path}: expected HTTP 200, got {response.status}")
            return body
    except urllib.error.HTTPError as exc:
        detail = exc.read(500).decode("utf-8", errors="replace")
        raise RuntimeError(f"{path}: HTTP {exc.code}: {detail}") from exc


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
    print("PASS POST /api/inspect")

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
    print("INVENTRA smoke checks passed.")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"FAIL: {error}", file=sys.stderr)
        sys.exit(1)
