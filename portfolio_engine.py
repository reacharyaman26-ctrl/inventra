"""Multi-product capital allocation with supplier reliability and order constraints."""
from __future__ import annotations
from typing import Any
import numpy as np
from scipy.stats import nbinom, poisson


def _finite_number(value: Any, label: str) -> float:
    if isinstance(value, (bool, np.bool_)):
        raise ValueError(f"{label} must be numeric, not boolean.")
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"{label} must be a finite number.") from exc
    if not np.isfinite(number):
        raise ValueError(f"{label} must be a finite number.")
    return number


def _distribution(mean: float, variance: float):
    mean = max(float(mean), 0.0)
    variance = max(float(variance), mean)
    if mean <= 0 or variance <= mean + 1e-9:
        return ("poisson", mean)
    shape = mean * mean / max(variance - mean, 1e-9)
    return ("nb", (shape, shape / (shape + mean)))


def _survival_one(dist, threshold: int) -> float:
    if threshold <= 0:
        return 1.0
    if dist[0] == "poisson":
        return float(poisson.sf(threshold - 1, dist[1]))
    shape, prob = dist[1]
    return float(nbinom.sf(threshold - 1, shape, prob))


def _supplier_demand_distribution(item: dict[str, Any]):
    mean, variance = item["daily_mean"], item["daily_variance"]
    base_days, delay_days = item["lead_time"], item["delay_days"]
    reliability = item["supplier_reliability"]
    # If a "late" delivery adds zero days, it has the same timing as an
    # on-time delivery. Keep a unit-mass baseline distribution instead of
    # creating a zero-weight mixture whose CDF can never reach the target.
    if reliability >= 1.0 or delay_days == 0:
        return [(1.0, _distribution(mean * base_days, variance * base_days))]
    components = [(reliability, _distribution(mean * base_days, variance * base_days))]
    components.append((1.0 - reliability,
                       _distribution(mean * (base_days + delay_days),
                                     variance * (base_days + delay_days))))
    return components


def _cdf_one(dist, value: int) -> float:
    if value < 0:
        return 0.0
    if dist[0] == "poisson":
        return float(poisson.cdf(value, dist[1]))
    shape, prob = dist[1]
    return float(nbinom.cdf(value, shape, prob))


def _pmf_one(dist, value: int) -> float:
    if value < 0:
        return 0.0
    if dist[0] == "poisson":
        return float(poisson.pmf(value, dist[1]))
    shape, prob = dist[1]
    return float(nbinom.pmf(value, shape, prob))


def _stockout_probability_with_timed_inbound(
    *, daily_mean: float, daily_variance: float, opening_stock: int,
    inbound_units: int, inbound_due_days: int, horizon_days: int,
) -> float:
    """Probability of any lead-window stockout with one receipt at its due day.

    Demand before the receipt must fit in opening stock. Demand after receipt
    must fit in opening stock plus the receipt. A receipt on/after the horizon
    cannot prevent a stockout inside that horizon.
    """
    horizon = int(horizon_days)
    stock = max(int(opening_stock), 0)
    inbound = max(int(inbound_units), 0)
    due = int(inbound_due_days)
    if horizon <= 0:
        return 0.0

    if inbound == 0 or due >= horizon:
        total = _distribution(daily_mean * horizon, daily_variance * horizon)
        return float(np.clip(_survival_one(total, stock + 1), 0.0, 1.0))

    if due <= 0:
        total = _distribution(daily_mean * horizon, daily_variance * horizon)
        return float(np.clip(_survival_one(total, stock + inbound + 1), 0.0, 1.0))

    before = _distribution(daily_mean * due, daily_variance * due)
    after_days = horizon - due
    after = _distribution(daily_mean * after_days, daily_variance * after_days)
    no_stockout = 0.0
    # Chunk the exact discrete convolution so large opening-stock inputs do
    # not create an unbounded temporary array.
    for start in range(0, stock + 1, 50000):
        demand_before = np.arange(start, min(stock + 1, start + 50000))
        if before[0] == "poisson":
            before_pmf = poisson.pmf(demand_before, before[1])
        else:
            before_shape, before_prob = before[1]
            before_pmf = nbinom.pmf(demand_before, before_shape, before_prob)
        remaining = stock + inbound - demand_before
        if after[0] == "poisson":
            after_cdf = poisson.cdf(remaining, after[1])
        else:
            after_shape, after_prob = after[1]
            after_cdf = nbinom.cdf(remaining, after_shape, after_prob)
        no_stockout += float(np.dot(before_pmf, after_cdf))
    return float(np.clip(1.0 - no_stockout, 0.0, 1.0))


def _portfolio_lead_time_stockout_probability(item: dict[str, Any]) -> float:
    """Mix timed-inbound stockout risk over on-time and delayed supplier lead times."""
    reliability = float(item["supplier_reliability"])
    lead = int(item["lead_time"])
    delay = int(item["delay_days"])
    scenarios = [(1.0, lead)] if reliability >= 1.0 or delay == 0 else [
        (reliability, lead), (1.0 - reliability, lead + delay)
    ]
    risk = 0.0
    for weight, horizon in scenarios:
        risk += weight * _stockout_probability_with_timed_inbound(
            daily_mean=item["daily_mean"],
            daily_variance=item["daily_variance"],
            opening_stock=int(np.floor(item["on_hand"])),
            inbound_units=int(np.floor(item["inbound_units"])),
            inbound_due_days=int(item["inbound_due_days"]),
            horizon_days=horizon,
        )
    return float(np.clip(risk, 0.0, 1.0))


def _survival(components, threshold: int) -> float:
    return float(sum(weight * _survival_one(dist, threshold)
                     for weight, dist in components))


def _mixture_quantile(components, service_level: float) -> int:
    """Smallest integer stock position whose mixture CDF reaches the target."""
    def cdf(value: int) -> float:
        return float(sum(weight * _cdf_one(dist, value) for weight, dist in components))
    if cdf(0) >= service_level:
        return 0
    upper = 1
    while cdf(upper) < service_level and upper < 1_000_000:
        upper *= 2
    if cdf(upper) < service_level:
        raise ValueError("Could not bracket the requested service-level quantile.")
    lower = 0
    while lower < upper:
        middle = (lower + upper) // 2
        if cdf(middle) >= service_level:
            upper = middle
        else:
            lower = middle + 1
    return int(lower)


def optimise_portfolio(products: list[dict[str, Any]], *, opening_cash: float,
                       max_units_per_product: int = 10000, max_total_units: int = 5000) -> dict[str, Any]:
    """Greedy marginal contribution/cash allocation; not an exact MILP.

    First purchase for a SKU must satisfy its MOQ. Later units are allocated
    one at a time. Capacity is a per-planning-cycle order cap.
    """
    opening_cash = _finite_number(opening_cash, "Opening cash")
    if opening_cash < 0:
        raise ValueError("Opening cash must be non-negative.")
    max_total_units = _finite_number(max_total_units, "Allocation search limit")
    if int(max_total_units) != max_total_units or not 1 <= max_total_units <= 5000:
        raise ValueError("Allocation search limit must be a whole number from 1 to 5000 units.")
    max_total_units = int(max_total_units)
    max_units_per_product = _finite_number(max_units_per_product, "Per-product allocation limit")
    if int(max_units_per_product) != max_units_per_product or not 1 <= max_units_per_product <= 1000000:
        raise ValueError("Per-product allocation limit must be a whole number from 1 to 1000000 units.")
    max_units_per_product = int(max_units_per_product)
    if not isinstance(products, list) or not products:
        raise ValueError("Provide a non-empty list of product assumptions.")
    if any(not isinstance(raw, dict) for raw in products):
        raise ValueError("Every product assumption must be an object.")
    prepared, seen = [], set()
    defaults = {"daily_mean": 0, "daily_variance": 0, "unit_cost": 0,
                "selling_price": 0, "on_hand": 0, "inbound_units": 0, "inbound_due_days": 0, "holding_cost": 0,
                "salvage_value": 0, "lead_time": 1, "supplier_reliability": 1.0,
                "delay_days": 0, "moq": 1, "capacity": max_units_per_product,
                "target_service_level": 0.95}
    for raw in products:
        sku = str(raw.get("product", "")).strip()
        if not sku or sku in seen:
            raise ValueError("Product identifiers must be non-empty and unique.")
        seen.add(sku)
        x = {}
        for key, default in defaults.items():
            value = raw.get(key, default)
            if isinstance(value, (bool, np.bool_)):
                raise ValueError(f"{key} must be numeric, not boolean, for {sku}.")
            try:
                numeric = float(value)
            except (TypeError, ValueError, OverflowError) as exc:
                raise ValueError(f"{key} must be a finite number for {sku}.") from exc
            if not np.isfinite(numeric):
                raise ValueError(f"{key} must be a finite number for {sku}.")
            x[key] = numeric
        if x["daily_mean"] < 0 or x["daily_variance"] < 0 or x["unit_cost"] <= 0:
            raise ValueError(f"Demand and variance must be non-negative and unit cost positive for {sku}.")
        if x["daily_mean"] == 0 and x["daily_variance"] > 0:
            raise ValueError(f"Positive demand variance cannot be paired with a zero mean for {sku}.")
        if any(x[k] < 0 for k in ("selling_price", "on_hand", "inbound_units", "holding_cost", "salvage_value")):
            raise ValueError(f"Prices, stock and costs cannot be negative for {sku}.")
        if x["lead_time"] < 1 or int(x["lead_time"]) != x["lead_time"]:
            raise ValueError(f"Lead time must be a positive whole number for {sku}.")
        if not 0 <= x["supplier_reliability"] <= 1:
            raise ValueError(f"Supplier reliability must be between 0 and 1 for {sku}.")
        if not 0 < x["target_service_level"] < 1:
            raise ValueError(f"Target service level must be strictly between 0 and 1 for {sku}.")
        for key, minimum in (("delay_days", 0), ("moq", 1), ("capacity", 0), ("inbound_due_days", 0)):
            if int(x[key]) != x[key] or x[key] < minimum:
                raise ValueError(f"{key} must be a whole number of at least {minimum} for {sku}.")
        for key in ("lead_time", "delay_days", "moq", "capacity"):
            x[key] = int(x[key])
        for key in ("on_hand", "inbound_units"):
            if not float(x[key]).is_integer():
                raise ValueError(f"{key} must be a whole number of units for {sku}.")
        x["supplier_name"] = str(raw.get("supplier_name", "")).strip()
        x["eligible_inbound_units"] = (
            x["inbound_units"] if x["inbound_units"] > 0
            and x["inbound_due_days"] <= x["lead_time"] else 0.0
        )
        x["available_inventory"] = x["on_hand"] + x["eligible_inbound_units"]
        x["dist"] = _supplier_demand_distribution(x)
        prepared.append({"product": sku, **x})

    cash = float(opening_cash)
    orders = {x["product"]: 0 for x in prepared}
    contributions = {x["product"]: 0.0 for x in prepared}

    def marginal_values(x, start: int, count: int):
        values = []
        for offset in range(count):
            threshold = int(np.floor(x["available_inventory"])) + start + offset + 1
            p_sell = _survival(x["dist"], threshold)
            values.append(x["selling_price"] * p_sell
                          + x["salvage_value"] * (1 - p_sell)
                          - x["holding_cost"] * (1 - p_sell) - x["unit_cost"])
        return values

    for _ in range(max_total_units):
        best = None
        for x in prepared:
            sku, cost = x["product"], x["unit_cost"]
            current = orders[sku]
            block = x["moq"] if current == 0 else 1
            if (x["capacity"] - current < block or block > max_units_per_product
                    or current + block > max_units_per_product
                    or sum(orders.values()) + block > max_total_units
                    or cost * block > cash + 1e-9):
                continue
            total_value = float(sum(marginal_values(x, current, block)))
            if total_value <= 1e-12:
                continue
            candidate = (total_value / (cost * block), total_value, sku, block, x)
            if best is None or candidate[:3] > best[:3]:
                best = candidate
        if best is None:
            break
        _, total_value, sku, block, x = best
        orders[sku] += block
        contributions[sku] += total_value
        cash -= x["unit_cost"] * block

    rows = []
    for x in prepared:
        sku = x["product"]
        position = x["available_inventory"] + orders[sku]
        target_position = _mixture_quantile(x["dist"], x["target_service_level"])
        target_order = max(0, target_position - int(np.floor(x["available_inventory"])))
        achieved_service = 1.0 - _survival(x["dist"], int(np.floor(position)) + 1)
        rows.append({
            "product": sku, "supplier_name": x["supplier_name"], "daily_mean": x["daily_mean"],
            "daily_variance": x["daily_variance"],
            "lead_time_demand_mean": x["daily_mean"] * (
                x["lead_time"] + (1 - x["supplier_reliability"]) * x["delay_days"]),
            "opening_inventory": x["on_hand"],
            "inbound_units": x["inbound_units"],
            "inbound_due_days": x["inbound_due_days"],
            "eligible_inbound_units": x["eligible_inbound_units"],
            "available_inventory_for_replenishment": x["available_inventory"],
            "recommended_order": int(orders[sku]),
            "ending_inventory_position": position,
            "target_service_level": x["target_service_level"],
            "target_inventory_position": target_position,
            "order_quantity_to_target_service_level": int(target_order),
            "achieved_modelled_service_level": float(achieved_service),
            "projected_service_level_after_replenishment": float(achieved_service),
            "service_level_shortfall": float(max(0.0, x["target_service_level"] - achieved_service)),
            "cash_allocated": float(orders[sku] * x["unit_cost"]),
            "expected_marginal_contribution": float(contributions[sku]),
            "estimated_lead_time_stockout_probability": _portfolio_lead_time_stockout_probability(x),
            "stockout_probability_basis": "Opening stock plus existing inbound only; receipts count from their due day; the new recommendation is excluded until it arrives.",
            "unit_cost": x["unit_cost"], "selling_price": x["selling_price"],
            "lead_time_days": x["lead_time"],
            "supplier_reliability_assumption": x["supplier_reliability"],
            "delay_days_if_late": x["delay_days"],
            "minimum_order_quantity": x["moq"],
            "supplier_capacity": x["capacity"],
            "capacity_utilisation": float(orders[sku] / x["capacity"]) if x["capacity"] else 0.0,
        })
    return {
        "allocation": rows, "opening_cash": float(opening_cash),
        "cash_allocated": float(opening_cash - cash), "cash_remaining": float(max(0, cash)),
        "products_considered": len(rows), "units_ordered": int(sum(orders.values())),
        "portfolio_expected_marginal_contribution": float(sum(contributions.values())),
        "method": "Greedy expected marginal contribution per unit of cash with supplier MOQ and capacity constraints",
        "demand_model": "On-time/delayed lead-time mixture of moment-matched Poisson or negative-binomial demand",
        "supplier_model": "User-specified on-time reliability; late orders add the configured delay days",
        "limitations": [
            "Capital allocation remains a greedy heuristic; the service-level target is a separate distributional quantile benchmark, not a globally optimal portfolio solution.",
            "The service-level quantile is conditional on the moment-matched Poisson/negative-binomial mixture and the user-specified supplier reliability assumptions.",
            "Historical sales are a demand proxy and do not reveal censored demand during stockouts.",
            "Daily demand increments are assumed independent; supplier lateness is represented by a two-point on-time/delayed mixture.",
            "Supplier reliability, delay days, MOQ, capacity, costs, prices, opening stock, inbound purchase-order quantities and due dates, and salvage values are user-supplied assumptions, not inferred from sales.",
            "The lead-time stockout probability is a first-passage calculation over the on-time and delayed lead-time scenarios. Existing inbound units count only from their due day; the new recommended order is excluded because it cannot prevent stockouts before it arrives. Demand increments are independent and moment-matched Poisson/negative-binomial distributions.",
            "The greedy expected-contribution allocator and target service-level order quantity remain aggregate approximations: they offset eligible inbound units against lead-time demand and do not fully optimise interim lost sales, timed target-stock quantiles or receipt-level cash flows.",
            "Expected contribution and stockout probabilities are modelled, not observed profit or guaranteed savings.",
            "The first order for each product must meet its MOQ; supplier capacity is a per-planning-cycle cap.",
            "Allocation search is capped by the configured incremental-unit limit (maximum 5,000 units per run)."
        ]
    }
