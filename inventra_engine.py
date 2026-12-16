"""INVENTRA's transparent inventory simulation and policy-selection engine.

All costs, prices, lead times, and opening stock are user-supplied assumptions.
Historical sales data does not reveal actual stockouts or inventory positions.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

import numpy as np
import pandas as pd


@dataclass
class SimulationResult:
    method: str
    safety_stock: float
    terminal_wealth: float
    ending_cash: float
    ending_inventory: float
    total_demand: float
    units_sold: float
    stockout_units: float
    fill_rate: float
    procurement_cost: float
    holding_cost: float
    revenue: float
    cash_constraint_days: int


def _forecast(history: list[float], method: str, alpha: float = 0.2) -> float:
    values = np.asarray(history, dtype=float)
    if len(values) == 0:
        return 0.0
    if method == "Historical average":
        return float(np.mean(values))
    if method == "7-day moving average":
        return float(np.mean(values[-7:]))
    if method == "Exponential smoothing":
        level = float(values[0])
        for value in values[1:]:
            level = alpha * float(value) + (1 - alpha) * level
        return level
    raise ValueError(f"Unknown forecasting method: {method}")


def simulate_policy(
    train: Iterable[float],
    test: Iterable[float],
    *,
    method: str,
    safety_stock: float,
    opening_cash: float,
    opening_inventory: float,
    unit_cost: float,
    selling_price: float,
    daily_holding_cost: float,
    lead_time: int,
    inventory_recovery: float = 1.0,
) -> SimulationResult:
    """Run a daily lost-sales simulation with cash-funded replenishment.

    Orders placed on day t arrive at the start of day t + lead_time.
    Orders are paid for when placed. No terminal pipeline is permitted:
    orders that cannot arrive by the final test day are not placed.
    """
    train_values = [float(x) for x in train]
    test_values = [float(x) for x in test]
    if not train_values or not test_values:
        raise ValueError("Training and test periods must both contain observations.")
    if not np.all(np.isfinite(train_values + test_values)):
        raise ValueError("Demand observations must all be finite numbers.")
    if any(x < 0 for x in train_values + test_values):
        raise ValueError("Demand observations cannot be negative.")
    numeric_inputs = [
        opening_cash, opening_inventory, unit_cost, selling_price,
        daily_holding_cost, safety_stock, inventory_recovery
    ]
    if not all(np.isfinite(float(x)) for x in numeric_inputs):
        raise ValueError("All financial and inventory inputs must be finite numbers.")
    if opening_cash < 0 or opening_inventory < 0 or safety_stock < 0:
        raise ValueError("Opening cash, opening inventory and safety stock cannot be negative.")
    if unit_cost <= 0 or selling_price < 0 or daily_holding_cost < 0:
        raise ValueError("Costs must be non-negative and unit cost must be positive.")
    if isinstance(lead_time, bool) or int(lead_time) != lead_time or lead_time < 0:
        raise ValueError("Lead time must be a non-negative whole number of days.")
    if not 0 <= inventory_recovery <= 1:
        raise ValueError("Inventory recovery must be between 0 and 1.")

    cash = float(opening_cash)
    inventory = float(opening_inventory)
    history = train_values.copy()
    pipeline: dict[int, float] = {}
    procurement = 0.0
    holding = 0.0
    revenue = 0.0
    total_demand = 0.0
    units_sold = 0.0
    stockouts = 0.0
    constraint_days = 0
    protection = lead_time + 1

    for day, actual_demand in enumerate(test_values):
        inventory += pipeline.pop(day, 0.0)

        forecast = _forecast(history, method)
        target = max(0.0, forecast * protection + float(safety_stock))
        inventory_position = inventory + sum(
            qty for arrival, qty in pipeline.items() if arrival <= len(test_values) - 1
        )
        desired_order = max(0.0, target - inventory_position)

        # Do not place orders that cannot arrive during the evaluation horizon.
        arrival_day = day + lead_time
        if desired_order > 0 and arrival_day < len(test_values):
            affordable = max(0.0, np.floor(cash / unit_cost))
            order_qty = min(desired_order, affordable)
            order_qty = float(np.floor(order_qty))
            if order_qty + 1e-9 < desired_order:
                constraint_days += 1
            if order_qty > 0:
                cash -= order_qty * unit_cost
                procurement += order_qty * unit_cost
                if lead_time == 0:
                    inventory += order_qty
                else:
                    pipeline[arrival_day] = pipeline.get(arrival_day, 0.0) + order_qty

        sold = min(inventory, actual_demand)
        missed = max(0.0, actual_demand - sold)
        inventory -= sold
        day_revenue = sold * selling_price
        cash += day_revenue
        day_holding = inventory * daily_holding_cost
        cash -= day_holding

        revenue += day_revenue
        holding += day_holding
        total_demand += actual_demand
        units_sold += sold
        stockouts += missed
        history.append(actual_demand)

    # No outstanding pipeline is valued at the horizon. Late orders were blocked.
    terminal_wealth = cash + inventory * unit_cost * inventory_recovery
    fill = 100.0 * units_sold / total_demand if total_demand else 100.0

    return SimulationResult(
        method=method,
        safety_stock=float(safety_stock),
        terminal_wealth=float(terminal_wealth),
        ending_cash=float(cash),
        ending_inventory=float(inventory),
        total_demand=float(total_demand),
        units_sold=float(units_sold),
        stockout_units=float(stockouts),
        fill_rate=float(fill),
        procurement_cost=float(procurement),
        holding_cost=float(holding),
        revenue=float(revenue),
        cash_constraint_days=int(constraint_days),
    )


def evaluate_policies(
    train: Iterable[float],
    test: Iterable[float],
    *,
    opening_cash: float,
    opening_inventory: float,
    unit_cost: float,
    selling_price: float,
    daily_holding_cost: float,
    lead_time: int,
    service_target: float,
    inventory_recovery: float = 1.0,
    safety_stock_grid: Iterable[int] = range(0, 1001, 50),
) -> tuple[pd.DataFrame, dict]:
    """Evaluate transparent candidate policies and select by service constraint.

    service_target is expressed as a percentage, e.g. 85 for 85%.
    If no policy reaches the requested service level, select the policy
    with the highest fill rate, breaking ties by terminal wealth.
    """
    if not np.isfinite(float(service_target)) or not 0 <= service_target <= 100:
        raise ValueError("Service target must be between 0 and 100.")

    # Materialise iterables once because every candidate reuses the same history.
    # This also makes generator inputs behave consistently across all candidates.
    train_values = tuple(float(x) for x in train)
    test_values = tuple(float(x) for x in test)
    buffers = tuple(float(x) for x in safety_stock_grid)
    if not buffers:
        raise ValueError("The safety-stock grid must contain at least one candidate.")

    rows = []
    methods = [
        "Historical average",
        "7-day moving average",
        "Exponential smoothing",
    ]
    for method in methods:
        for buffer in buffers:
            result = simulate_policy(
                train_values, test_values,
                method=method,
                safety_stock=float(buffer),
                opening_cash=opening_cash,
                opening_inventory=opening_inventory,
                unit_cost=unit_cost,
                selling_price=selling_price,
                daily_holding_cost=daily_holding_cost,
                lead_time=lead_time,
                inventory_recovery=inventory_recovery,
            )
            rows.append(result.__dict__)

    table = pd.DataFrame(rows)
    feasible = table[table["fill_rate"] >= service_target]
    if not feasible.empty:
        chosen = feasible.sort_values(
            ["terminal_wealth", "fill_rate"], ascending=[False, False]
        ).iloc[0]
        status = "Service target achieved by selected policy."
    else:
        chosen = table.sort_values(
            ["fill_rate", "terminal_wealth"], ascending=[False, False]
        ).iloc[0]
        status = (
            "No tested policy reached the service target. "
            "Selected the highest-fill policy; consider more capital, "
            "shorter lead time, or a lower service target."
        )

    return table.sort_values(
        ["terminal_wealth"], ascending=False
    ).reset_index(drop=True), {
        "status": status,
        "selected": chosen.to_dict(),
        "service_feasible": bool(chosen["fill_rate"] >= service_target),
    }
