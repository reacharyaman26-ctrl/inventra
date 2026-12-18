"""Dynamic, capital-constrained inventory simulation with Bayesian information acquisition.

This is a Monte Carlo research baseline, not an exact dynamic-programming solution.
Baseline demand follows a Gamma-Poisson hierarchy. Optional deterministic step shocks
allow robustness tests under a known, deliberately misspecified regime change.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import numpy as np
import pandas as pd
from scipy.stats import nbinom

from advanced_models import value_of_information_gamma_poisson


def _lead_protection_days(lead_time: int) -> int:
    """Demand days exposed before an order placed now becomes available.

    Orders are placed before today's demand and arrive at the start of
    day+lead_time. Thus a positive L-day lead exposes L demand days; a
    zero-day order arrives immediately but still uses a one-day demand
    target for today's demand decision.
    """
    return max(int(lead_time), 1)


@dataclass
class DynamicEpisode:
    terminal_wealth: float
    ending_cash: float
    ending_inventory: float
    total_demand: float
    units_sold: float
    lost_sales: float
    fill_rate: float
    procurement_cost: float
    holding_cost: float
    unpaid_holding_cost: float
    information_cost: float
    censored_demand_days: int

    information_days: int
    cash_constraint_days: int
    posterior_mean_daily: float
    high_regime_days: int
    low_regime_days: int


def _validate(*, horizon, opening_cash, opening_inventory, unit_cost,
              selling_price, holding_cost, lead_time, service_level,
              prior_shape, prior_rate, sample_days, information_cost,
              recovery_rate, demand_shock_multiplier, demand_shock_day,
              demand_process, demand_dispersion, regime_persistence,
              regime_high_multiplier, initial_high_probability,
              minimum_cash_reserve, posterior_discount):
    integer_inputs = (
        ("Horizon", horizon, 2),
        ("Lead time", lead_time, 0),
        ("Sample days", sample_days, 1),
        ("Opening inventory", opening_inventory, 0),
    )
    for label, value, minimum in integer_inputs:
        if (isinstance(value, (bool, np.bool_))
                or not np.isfinite(value)
                or int(value) != value
                or value < minimum):
            raise ValueError(f"{label} must be a finite whole number of at least {minimum}.")
    vals = [opening_cash, unit_cost, selling_price, holding_cost, service_level,
            prior_shape, prior_rate, information_cost, recovery_rate,
            minimum_cash_reserve]
    if (any(isinstance(value, (bool, np.bool_)) for value in vals)
            or not np.all(np.isfinite(vals))):
        raise ValueError("All financial and distribution inputs must be finite numeric values, not booleans.")
    if opening_cash < 0 or opening_inventory < 0 or unit_cost <= 0 or minimum_cash_reserve < 0:
        raise ValueError("Cash, inventory and minimum cash reserve must be non-negative; unit cost must be positive.")
    if selling_price <= 0 or holding_cost < 0 or information_cost < 0:
        raise ValueError("Selling price must be positive; costs cannot be negative.")
    if not 0 < service_level < 1 or prior_shape <= 0 or prior_rate <= 0:
        raise ValueError("Service level must be in (0,1) and Gamma prior parameters positive.")
    if not 0 <= recovery_rate <= 1:
        raise ValueError("Recovery rate must be between zero and one.")
    if isinstance(demand_shock_multiplier, (bool, np.bool_)) or not np.isfinite(demand_shock_multiplier) or demand_shock_multiplier <= 0:
        raise ValueError("Demand shock multiplier must be positive and finite.")
    if demand_shock_day is not None and (
            isinstance(demand_shock_day, (bool, np.bool_))
            or not np.isfinite(demand_shock_day)
            or int(demand_shock_day) != demand_shock_day
            or demand_shock_day < 0
            or demand_shock_day >= horizon):
        raise ValueError("Demand shock day must be a finite whole day within the horizon.")
    if demand_process not in {"gamma_poisson", "overdispersed_negative_binomial", "markov_regime_switching"}:
        raise ValueError("Demand process must be gamma_poisson, overdispersed_negative_binomial or markov_regime_switching.")
    if isinstance(demand_dispersion, (bool, np.bool_)) or not np.isfinite(demand_dispersion) or demand_dispersion <= 0:
        raise ValueError("Demand dispersion must be positive and finite.")
    if isinstance(regime_persistence, (bool, np.bool_)) or not np.isfinite(regime_persistence) or not 0 <= regime_persistence <= 1:
        raise ValueError("Regime persistence must be between zero and one.")
    if isinstance(regime_high_multiplier, (bool, np.bool_)) or not np.isfinite(regime_high_multiplier) or regime_high_multiplier <= 1:
        raise ValueError("High-regime multiplier must be greater than one.")
    if isinstance(initial_high_probability, (bool, np.bool_)) or not np.isfinite(initial_high_probability) or not 0 <= initial_high_probability <= 1:
        raise ValueError("Initial high-regime probability must be between zero and one.")
    if isinstance(posterior_discount, (bool, np.bool_)) or not np.isfinite(posterior_discount) or not 0 < posterior_discount <= 1:
        raise ValueError("Posterior discount must be in (0, 1].")


def simulate_dynamic_episode(
    *, seed: int = 42, horizon: int = 60, opening_cash: float = 1000,
    opening_inventory: int = 0, unit_cost: float = 4, selling_price: float = 8,
    holding_cost: float = 0.05, lead_time: int = 2, service_level: float = 0.90,
    prior_shape: float = 4, prior_rate: float = 1,
    sample_days: int = 3, information_cost: float = 5,
    acquire_information: bool = True, recovery_rate: float = 0.75,
    demand_shock_multiplier: float = 1.0, demand_shock_day: int | None = None,
    demand_process: str = "gamma_poisson", demand_dispersion: float = 5.0,
    regime_persistence: float = 0.90, regime_high_multiplier: float = 2.0,
    initial_high_probability: float = 0.25,
    minimum_cash_reserve: float = 0.0, posterior_discount: float = 1.0,
) -> DynamicEpisode:
    """Simulate one episode; all demand and information signals share one latent rate."""
    _validate(
        horizon=horizon, opening_cash=opening_cash, opening_inventory=opening_inventory,
        unit_cost=unit_cost, selling_price=selling_price, holding_cost=holding_cost,
        lead_time=lead_time, service_level=service_level, prior_shape=prior_shape,
        prior_rate=prior_rate, sample_days=sample_days, information_cost=information_cost,
        recovery_rate=recovery_rate, demand_shock_multiplier=demand_shock_multiplier,
        demand_shock_day=demand_shock_day, demand_process=demand_process,
        demand_dispersion=demand_dispersion, regime_persistence=regime_persistence,
        regime_high_multiplier=regime_high_multiplier,
        initial_high_probability=initial_high_probability,
        minimum_cash_reserve=minimum_cash_reserve,
        posterior_discount=posterior_discount,
    )
    if (isinstance(seed, (bool, np.bool_))
            or not isinstance(seed, (int, np.integer))
            or seed < 0):
        raise ValueError("Seed must be a non-negative whole number.")
    latent_rng, demand_rng, signal_rng, regime_rng = [
        np.random.default_rng(s) for s in np.random.SeedSequence(seed).spawn(4)
    ]
    latent_rate = float(latent_rng.gamma(prior_shape, 1.0 / prior_rate))
    shape, rate = float(prior_shape), float(prior_rate)
    cash, inventory = float(opening_cash), float(opening_inventory)
    pipeline: dict[int, float] = {}
    totals = dict(demand=0.0, sold=0.0, lost=0.0, procurement=0.0,
                  holding=0.0, unpaid_holding=0.0, info_cost=0.0)
    info_days = constraint_days = censored_demand_days = 0
    protection = _lead_protection_days(lead_time)
    high_regime = bool(regime_rng.random() < initial_high_probability) if demand_process == "markov_regime_switching" else False
    regime_days = {"low": 0, "high": 0}

    for day in range(int(horizon)):
        # Discount accumulated evidence toward the original prior. A value of 1
        # recovers stationary conjugate updating; lower values forget old data.
        shape = prior_shape + (shape - prior_shape) * posterior_discount
        rate = prior_rate + (rate - prior_rate) * posterior_discount
        if demand_process == "markov_regime_switching" and day > 0 and regime_rng.random() >= regime_persistence:
            high_regime = not high_regime
        regime_days["high" if high_regime else "low"] += 1
        inventory += pipeline.pop(day, 0.0)

        # Purchase an independent sample only when its estimated net value is positive.
        underage = max(selling_price - unit_cost, 1e-6)
        overage = unit_cost + holding_cost * protection
        can_buy_signal = (cash - information_cost >= minimum_cash_reserve
                           and day + int(lead_time) < horizon)
        if acquire_information and can_buy_signal:
            voi = value_of_information_gamma_poisson(
                prior_shape=shape, prior_rate=rate, sample_days=int(sample_days),
                protection_days=protection, underage_cost=underage,
                overage_cost=overage, information_cost=information_cost,
                simulations=1200, seed=seed + day,
            )
            if voi["acquire_information"]:
                signal_rate = latent_rate * (regime_high_multiplier if demand_process == "markov_regime_switching" and high_regime else 1.0)
                signal = int(signal_rng.poisson(signal_rate * sample_days))
                shape += signal
                rate += sample_days
                cash -= information_cost
                totals["info_cost"] += information_cost
                info_days += 1

        # Posterior predictive reorder point for the lead-time protection period.
        prob = rate / (rate + protection)
        target = int(nbinom.ppf(service_level, shape, prob))
        inventory_position = inventory + sum(pipeline.values())
        desired = max(0, target - inventory_position)

        arrival_day = day + int(lead_time)
        if desired > 0 and arrival_day < horizon:
            affordable = int(np.floor(max(cash - minimum_cash_reserve, 0.0) / unit_cost))
            order = min(desired, affordable)
            if order < desired:
                constraint_days += 1
            if order:
                cash -= order * unit_cost
                totals["procurement"] += order * unit_cost
                if lead_time == 0:
                    inventory += order
                else:
                    pipeline[arrival_day] = pipeline.get(arrival_day, 0.0) + order

        regime_multiplier = regime_high_multiplier if demand_process == "markov_regime_switching" and high_regime else 1.0
        demand_rate_today = latent_rate * regime_multiplier * (demand_shock_multiplier if demand_shock_day is not None and day >= demand_shock_day else 1.0)
        if demand_process in {"gamma_poisson", "markov_regime_switching"}:
            demand = int(demand_rng.poisson(demand_rate_today))
        else:
            probability = demand_dispersion / (demand_dispersion + demand_rate_today)
            demand = int(demand_rng.negative_binomial(demand_dispersion, probability))
        available = inventory
        sold = min(available, demand)
        lost = demand - sold
        inventory -= sold
        cash += sold * selling_price
        day_holding = inventory * holding_cost
        # Holding expense is accrued in full, but cannot create fictional
        # negative cash. Any unpaid amount remains a liability in terminal wealth.
        paid_holding = min(cash, day_holding)
        cash -= paid_holding
        totals["unpaid_holding"] += day_holding - paid_holding

        totals["demand"] += demand
        totals["sold"] += sold
        totals["lost"] += lost
        totals["holding"] += day_holding

        # Sales reveal demand only when there was no stockout. Censored sales are
        # deliberately excluded rather than falsely treated as full demand.
        if lost == 0:
            shape += demand
            rate += 1.0
        else:
            # Sales are only a lower bound on demand during a stockout.
            # Do not treat the observed sales count as an exact Poisson draw.
            censored_demand_days += 1

    fill = 100.0 * totals["sold"] / totals["demand"] if totals["demand"] else 100.0
    wealth = (cash + inventory * unit_cost * recovery_rate
              - totals["unpaid_holding"])
    return DynamicEpisode(
        terminal_wealth=float(wealth), ending_cash=float(cash),
        ending_inventory=float(inventory), total_demand=float(totals["demand"]),
        units_sold=float(totals["sold"]), lost_sales=float(totals["lost"]),
        fill_rate=float(fill), procurement_cost=float(totals["procurement"]),
        holding_cost=float(totals["holding"]),
        unpaid_holding_cost=float(totals["unpaid_holding"]),
        information_cost=float(totals["info_cost"]),
        censored_demand_days=int(censored_demand_days),
        information_days=int(info_days), cash_constraint_days=int(constraint_days),
        posterior_mean_daily=float(shape / rate),
        high_regime_days=int(regime_days["high"]),
        low_regime_days=int(regime_days["low"]),
    )


def compare_information_policies(*, replications: int = 100, seed: int = 42, **kwargs):
    """Paired Monte Carlo comparison with and without paid information acquisition."""
    if (isinstance(replications, (bool, np.bool_))
            or not np.isfinite(replications)
            or int(replications) != replications
            or replications < 2):
        raise ValueError("Replications must be a finite whole number of at least two.")
    if (isinstance(seed, (bool, np.bool_))
            or not isinstance(seed, (int, np.integer))
            or seed < 0):
        raise ValueError("Seed must be a non-negative whole number.")
    rows = []
    for i in range(int(replications)):
        common_seed = int(seed) + i
        for enabled in (False, True):
            result = simulate_dynamic_episode(
                seed=common_seed, acquire_information=enabled, **kwargs
            )
            row = asdict(result)
            row["policy"] = "Information enabled" if enabled else "No paid information"
            row["replication"] = i
            rows.append(row)
    detail = pd.DataFrame(rows)
    metrics = [
        "terminal_wealth", "fill_rate", "lost_sales", "procurement_cost",
        "holding_cost", "unpaid_holding_cost", "information_cost", "information_days",
        "censored_demand_days", "cash_constraint_days",
    ]
    summary = detail.groupby("policy")[metrics].agg(["mean", "std"]).round(4)
    return detail, summary



def paired_bootstrap_effects(detail: pd.DataFrame, *, metrics=None, seed: int = 2026,
                             bootstrap_samples: int = 2000) -> list[dict]:
    """Bootstrap paired policy differences (information enabled minus control).

    Resampling is performed over replication IDs, preserving the common-random-
    number pairing. Percentile intervals describe Monte Carlo uncertainty under
    the supplied simulation design, not uncertainty about real-world outcomes.
    """
    if metrics is None:
        metrics = [
            "terminal_wealth", "fill_rate", "lost_sales", "procurement_cost",
            "holding_cost", "unpaid_holding_cost", "information_cost",
            "censored_demand_days", "cash_constraint_days",
        ]
    if not isinstance(detail, pd.DataFrame):
        raise ValueError("Paired results must be supplied as a pandas DataFrame.")
    if (isinstance(bootstrap_samples, (bool, np.bool_))
            or not np.isfinite(bootstrap_samples)
            or int(bootstrap_samples) != bootstrap_samples
            or bootstrap_samples < 100):
        raise ValueError("Bootstrap samples must be a finite whole number of at least 100.")
    if (not isinstance(metrics, (list, tuple))
            or not metrics
            or any(not isinstance(metric, str) or not metric.strip() for metric in metrics)
            or len(set(metrics)) != len(metrics)):
        raise ValueError("Metrics must be a non-empty list of unique column names.")
    if (isinstance(seed, (bool, np.bool_))
            or not isinstance(seed, (int, np.integer))
            or seed < 0):
        raise ValueError("Seed must be a non-negative whole number.")
    required = {"replication", "policy", *metrics}
    missing = required.difference(detail.columns)
    if missing:
        raise ValueError(f"Paired results are missing required columns: {sorted(missing)}")
    if detail.empty or detail["replication"].isna().any() or detail["policy"].isna().any():
        raise ValueError("Paired results must contain replication IDs and policy labels.")
    if detail.duplicated(["replication", "policy"]).any():
        raise ValueError("Each replication must contain exactly one row per policy.")
    enabled_name = "Information enabled"
    control_name = "No paid information"
    if set(detail["policy"].unique()) != {enabled_name, control_name}:
        raise ValueError("Only the two expected paired policy labels are allowed.")
    policy_counts = detail.groupby("replication")["policy"].nunique()
    if not (policy_counts == 2).all():
        raise ValueError("Every replication must contain both paired policies.")
    if not np.isfinite(detail[metrics].to_numpy(dtype=float)).all():
        raise ValueError("Bootstrap metrics must contain only finite numeric values.")
    pivoted = detail.pivot(index="replication", columns="policy", values=metrics)
    if pivoted.isna().any().any():
        raise ValueError("Every replication must have complete finite results for both policies.")
    rng = np.random.default_rng(seed)
    n = len(pivoted)
    if n < 2:
        raise ValueError("At least two paired replications are required.")
    effects = []
    for metric in metrics:
        paired = (pivoted[(metric, enabled_name)] - pivoted[(metric, control_name)]).to_numpy(dtype=float)
        draws = rng.integers(0, n, size=(int(bootstrap_samples), n))
        boot_means = paired[draws].mean(axis=1)
        effects.append({
            "metric": metric,
            "difference_mean": float(paired.mean()),
            "ci_95_low": float(np.quantile(boot_means, 0.025)),
            "ci_95_high": float(np.quantile(boot_means, 0.975)),
            "replications": int(n),
            "interpretation": "Information enabled minus no paid information",
        })
    return effects
