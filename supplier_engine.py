"""Supplier performance analytics from purchase-order and receipt records."""
from __future__ import annotations
from typing import Any
import numpy as np
import pandas as pd


def analyse_supplier_history(
    frame: pd.DataFrame, *, supplier_column: str, order_date_column: str,
    promised_date_column: str, received_date_column: str,
    purchase_order_column: str | None = None,
    prior_on_time_rate: float = 0.90, prior_strength: float = 10.0,
) -> dict[str, Any]:
    """Estimate supplier delivery performance from one row per completed PO.

    The Beta-Binomial posterior shrinks small samples toward a transparent
    prior. It is a descriptive estimate, not a guarantee of future delivery.
    """
    required = [supplier_column, order_date_column, promised_date_column, received_date_column]
    if any(not isinstance(column, str) or not column.strip() for column in required):
        raise ValueError("Choose non-empty column names for supplier and all three dates.")
    if purchase_order_column is not None:
        if not isinstance(purchase_order_column, str) or not purchase_order_column.strip():
            raise ValueError("Purchase-order identifier column must be non-empty when provided.")
        required.append(purchase_order_column)
    if len(set(required)) != len(required):
        raise ValueError("Supplier, order, promised, received and purchase-order fields must use distinct columns.")
    missing = [c for c in required if c not in frame.columns]
    if missing:
        raise ValueError(f"Missing selected columns: {missing}")
    if (isinstance(prior_on_time_rate, (bool, np.bool_))
            or isinstance(prior_strength, (bool, np.bool_))
            or not np.isfinite(prior_on_time_rate)
            or not 0 < prior_on_time_rate < 1
            or not np.isfinite(prior_strength)
            or prior_strength <= 0):
        raise ValueError("Prior rate must be finite and between 0 and 1; prior strength must be finite and positive.")

    data = frame[required].copy()
    duplicate_records_removed = 0
    if purchase_order_column is not None:
        identifiers = data[purchase_order_column].astype("string").str.strip()
        if identifiers.isna().any() or identifiers.eq("").any():
            raise ValueError("Purchase-order identifiers must be present on every row when duplicate checking is enabled.")
        data["_po_id"] = identifiers
        duplicated = data[data["_po_id"].duplicated(keep=False)]
        if not duplicated.empty:
            compared = [column for column in required if column != purchase_order_column]
            conflicts = duplicated.groupby("_po_id", dropna=False)[compared].nunique(dropna=False).gt(1).any(axis=1)
            if conflicts.any():
                examples = ", ".join(map(str, conflicts[conflicts].index[:5]))
                raise ValueError(
                    "Conflicting rows share a purchase-order identifier "
                    f"({examples}). Resolve partial or conflicting receipt records before analysis."
                )
            before = len(data)
            data = data.drop_duplicates(subset=["_po_id"], keep="first").copy()
            duplicate_records_removed = before - len(data)
    data["_supplier"] = data[supplier_column].astype("string").str.strip()
    data["_ordered"] = pd.to_datetime(data[order_date_column], format="mixed", errors="coerce", utc=True)
    data["_promised"] = pd.to_datetime(data[promised_date_column], format="mixed", errors="coerce", utc=True)
    data["_received"] = pd.to_datetime(data[received_date_column], format="mixed", errors="coerce", utc=True)
    data = data.dropna(subset=["_supplier", "_ordered", "_promised", "_received"])
    data = data[data["_supplier"] != ""]
    data = data[(data["_received"] >= data["_ordered"]) &
                (data["_promised"] >= data["_ordered"])]
    if data.empty:
        raise ValueError("No valid completed purchase orders remain after date validation.")

    data["_actual_lead_days"] = (
        (data["_received"] - data["_ordered"]).dt.total_seconds() / 86400
    )
    data["_promised_lead_days"] = (
        (data["_promised"] - data["_ordered"]).dt.total_seconds() / 86400
    )
    data["_late_days"] = (
        (data["_received"] - data["_promised"]).dt.total_seconds() / 86400
    ).clip(lower=0)
    data["_on_time"] = data["_received"] <= data["_promised"]

    prior_success = prior_on_time_rate * prior_strength
    prior_failure = (1 - prior_on_time_rate) * prior_strength
    rows = []
    for supplier, group in data.groupby("_supplier", sort=True):
        n = len(group)
        on_time = int(group["_on_time"].sum())
        late = group.loc[~group["_on_time"], "_late_days"]
        posterior = (on_time + prior_success) / (n + prior_strength)
        rows.append({
            "supplier": str(supplier),
            "completed_orders": int(n),
            "on_time_orders": on_time,
            "late_orders": int(n - on_time),
            "observed_on_time_rate": float(on_time / n),
            "posterior_on_time_reliability": float(posterior),
            "mean_actual_lead_days": float(group["_actual_lead_days"].mean()),
            "median_actual_lead_days": float(group["_actual_lead_days"].median()),
            "lead_time_sd_days": float(group["_actual_lead_days"].std(ddof=1)) if n > 1 else 0.0,
            "p90_actual_lead_days": float(group["_actual_lead_days"].quantile(0.90)),
            "mean_delay_if_late_days": float(late.mean()) if len(late) else 0.0,
            "p90_delay_if_late_days": float(late.quantile(0.90)) if len(late) else 0.0,
            "sample_warning": "Low sample: treat estimate cautiously." if n < 10 else None,
        })
    return {
        "suppliers": rows,
        "records_received": int(len(frame)),
        "valid_completed_orders": int(len(data)),
        "excluded_records": int(len(frame) - len(data) - duplicate_records_removed),
        "duplicate_records_removed": int(duplicate_records_removed),
        "prior": {"distribution": "Beta-Binomial", "prior_mean": prior_on_time_rate,
                  "prior_strength_orders": prior_strength},
        "method": "Completed-PO on-time rate with Beta-Binomial shrinkage; calendar-day lead-time summaries.",
        "limitations": [
            "Only completed purchase orders with valid order, promised and received dates are analysed.",
            "Each retained row is treated as one completed order; partial deliveries and multiple receipt events are not modelled.",
            "Duplicate purchase-order IDs are removed only when all mapped supplier/date fields match exactly; conflicting IDs are rejected rather than silently combined.",
            "The posterior reliability is shrunk toward the displayed prior and is sensitive to that prior, especially for small samples.",
            "Historical delivery performance is descriptive and may not predict future performance or a changed supplier relationship.",
            "Supplier-level results do not establish product-specific performance unless the purchase-order records are correctly mapped to SKUs.",
        ],
    }
