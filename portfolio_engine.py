"""Multi-product shared-capital allocation under uncertain lead-time demand."""
from __future__ import annotations
from typing import Any
import numpy as np
from scipy.stats import nbinom, poisson


def _distribution(mean: float, variance: float):
    mean = max(float(mean), 0.0)
    variance = max(float(variance), mean)
    if mean <= 0 or variance <= mean + 1e-9:
        return ("poisson", mean)
    shape = mean * mean / max(variance - mean, 1e-9)
    return ("nb", (shape, shape / (shape + mean)))


def _survival(dist, threshold: int) -> float:
    if threshold <= 0:
        return 1.0
    if dist[0] == "poisson":
        return float(poisson.sf(threshold - 1, dist[1]))
    shape, prob = dist[1]
    return float(nbinom.sf(threshold - 1, shape, prob))


def optimise_portfolio(products: list[dict[str, Any]], *, opening_cash: float,
                       max_units_per_product: int = 10000, max_total_units: int = 5000) -> dict[str, Any]:
    """Greedy marginal expected contribution/cash allocation; not an exact MILP."""
    if not np.isfinite(opening_cash) or opening_cash < 0:
        raise ValueError("Opening cash must be finite and non-negative.")
    if isinstance(max_total_units, bool) or int(max_total_units) != max_total_units or not 1 <= max_total_units <= 5000:
        raise ValueError("Allocation search limit must be from 1 to 5000 units.")
    if not products:
        raise ValueError("Provide at least one product.")
    prepared, seen = [], set()
    for raw in products:
        sku = str(raw.get("product", "")).strip()
        if not sku or sku in seen:
            raise ValueError("Product identifiers must be non-empty and unique.")
        seen.add(sku)
        x = {k: float(raw.get(k, d)) for k, d in {
            "daily_mean": 0, "daily_variance": 0, "unit_cost": 0,
            "selling_price": 0, "on_hand": 0, "holding_cost": 0,
            "salvage_value": 0, "lead_time": 1}.items()}
        if not all(np.isfinite(v) for v in x.values()):
            raise ValueError(f"All assumptions for {sku} must be finite.")
        if x["daily_mean"] < 0 or x["daily_variance"] < 0 or x["unit_cost"] <= 0:
            raise ValueError(f"Demand and variance must be non-negative and unit cost positive for {sku}.")
        if any(x[k] < 0 for k in ("selling_price", "on_hand", "holding_cost", "salvage_value")):
            raise ValueError(f"Prices, stock and costs cannot be negative for {sku}.")
        if x["lead_time"] < 1 or int(x["lead_time"]) != x["lead_time"]:
            raise ValueError(f"Lead time must be a positive whole number for {sku}.")
        mu = x["daily_mean"] * x["lead_time"]
        var = x["daily_variance"] * x["lead_time"]
        prepared.append({"product": sku, **x, "dist": _distribution(mu, var)})
    cash = float(opening_cash)
    orders = {x["product"]: 0 for x in prepared}
    contributions = {x["product"]: 0.0 for x in prepared}
    # Greedy ranking is recalculated after every unit because marginal demand
    # coverage falls as stock is added. All products draw from one cash pool.
    for _ in range(min(max_units_per_product * len(prepared), max_total_units)):
        best = None
        for x in prepared:
            sku, cost = x["product"], x["unit_cost"]
            if orders[sku] >= max_units_per_product or cost > cash + 1e-9:
                continue
            threshold = int(np.floor(x["on_hand"])) + orders[sku] + 1
            p_sell = _survival(x["dist"], threshold)
            value = (x["selling_price"] * p_sell
                     + x["salvage_value"] * (1 - p_sell)
                     - x["holding_cost"] * (1 - p_sell) - cost)
            if value <= 1e-12:
                continue
            candidate = (value / cost, value, sku, x)
            if best is None or candidate[:3] > best[:3]:
                best = candidate
        if best is None:
            break
        _, value, sku, x = best
        orders[sku] += 1
        contributions[sku] += value
        cash -= x["unit_cost"]
    rows = []
    for x in prepared:
        sku = x["product"]
        position = x["on_hand"] + orders[sku]
        rows.append({
            "product": sku, "daily_mean": x["daily_mean"],
            "daily_variance": x["daily_variance"],
            "lead_time_demand_mean": x["daily_mean"] * x["lead_time"],
            "opening_inventory": x["on_hand"],
            "recommended_order": int(orders[sku]),
            "ending_inventory_position": position,
            "cash_allocated": float(orders[sku] * x["unit_cost"]),
            "expected_marginal_contribution": float(contributions[sku]),
            "estimated_lead_time_stockout_probability": _survival(x["dist"], int(np.floor(position)) + 1),
            "unit_cost": x["unit_cost"], "selling_price": x["selling_price"],
            "lead_time_days": int(x["lead_time"])})
    return {
        "allocation": rows, "opening_cash": float(opening_cash),
        "cash_allocated": float(opening_cash - cash), "cash_remaining": float(max(0, cash)),
        "products_considered": len(rows), "units_ordered": int(sum(orders.values())),
        "portfolio_expected_marginal_contribution": float(sum(contributions.values())),
        "method": "Greedy expected marginal contribution per unit of cash",
        "demand_model": "Moment-matched Poisson or negative-binomial lead-time demand",
        "limitations": [
            "Transparent allocation heuristic, not an exact global integer-programming optimum.",
            "Historical sales are a demand proxy and do not reveal censored demand during stockouts.",
            "Lead-time demand assumes independent daily increments and stable fitted mean and variance.",
            "Costs, prices, opening stock and lead times are user-supplied assumptions.",
            "Expected contribution is modelled, not observed profit or guaranteed savings.",
            "Allocation search is capped by the configured incremental-unit limit (maximum 5,000 per run)."]}
