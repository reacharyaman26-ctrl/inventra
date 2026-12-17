# INVENTRA dynamic inventory and information model

## 1. Research question

How should a capital-constrained firm jointly choose replenishment and demand-information acquisition while respecting a minimum liquidity reserve over a finite horizon with uncertain demand?

## 2. Model scope and timing

The initial computational model is a single-SKU, finite-horizon, lost-sales system with cash-funded procurement, fixed supplier lead time, per-unit holding costs, and a stationary but unknown Poisson demand rate. The unknown rate is represented by a Gamma prior. This is a deliberately tractable baseline, not a claim that retail demand is stationary.

At the beginning of period t:
1. Receive orders whose lead time has elapsed.
2. Optionally purchase an independent demand-information sample.
3. Update the Gamma posterior using the sample.
4. Choose a cash-feasible replenishment quantity.
5. Realise demand, sell available units, and record lost sales.
6. Update the posterior from uncensored point-of-sale observations only.
7. Pay holding costs and move to the next period.

Orders are paid for when placed. Orders that cannot arrive within the horizon are not placed. The baseline excludes backorders, trade credit, multiple SKUs, stochastic lead times, returns, and supplier constraints. The simulator also includes a separate Markov regime-switching environment for robustness analysis. A two-state chain (low/high) remains in its current state with probability \(r\) each day and switches with probability \(1-r\). The high state multiplies the latent baseline demand rate by \(g>1\); the initial high-state probability is configurable. This symmetric transition design is intentionally simple and should not be mistaken for a fitted regime model.

## 3. State, actions, and uncertainty

Let the state at the start of period t be
\[
s_t=(C_t,I_t,\mathcal P_t,a_t,b_t),
\]
where C is cash, I is on-hand inventory, \(\mathcal P_t\) is the outstanding-order pipeline, and \(\lambda\mid\mathcal H_t\sim\mathrm{Gamma}(a_t,b_t)\) uses the shape-rate parameterisation.

Actions are:
- \(u_t\in\{0,1\}\): whether to acquire a sample of \(m\) demand observations at information cost k
- \(q_t\in\mathbb Z_{\geq0}\): replenishment quantity, subject to \(cq_t\leq C_t-ku_t-R_{\min}\)

The minimum liquidity reserve \(R_{\min}\) is an exogenous user-specified decision-time spending buffer, not an optimised action. Information acquisition is permitted only when \(C_t-k\geq R_{\min}\), and procurement is funded only from cash above the reserve. Subsequent holding charges can still push cash below the reserve; the buffer is not a guarantee of non-negative cash in every period. The reserve is varied in one-factor sensitivity experiments to quantify the inventory/information/liquidity trade-off; the current model does not solve for an optimal reserve level.

Conditional on the latent rate, daily demand is Poisson:
\[
D_t\mid\lambda\sim\mathrm{Poisson}(\lambda).
\]
A paid sample total \(Y_t\mid\lambda\sim\mathrm{Poisson}(m\lambda)\) updates the posterior. With a Gamma(shape a, rate b) prior:
\[
a_t^+=a_t+Y_t,\qquad b_t^+=b_t+m.
\]
When inventory is sufficient to meet demand, the uncensored sales observation updates the posterior by adding observed demand and one observation day. If a stockout occurs, the sales count is censored and is not treated as the true demand count.

The posterior predictive demand over an h-day protection period is negative-binomial:
\[
D_{t:t+h-1}\mid\mathcal H_t\sim\mathrm{NegBin}\left(a_t,\frac{b_t}{b_t+h}\right),
\]
with mean \(ha_t/b_t\) and variance \(ha_t/b_t+h^2a_t/b_t^2\).

## 4. Inventory and cash transitions

Let \(A_t\) be pipeline arrivals at the start of period t and \(L\) the fixed lead time. Available stock before sales is:
\[
X_t=I_t+A_t+q_t\mathbf 1_{\{L=0\}}.
\]
Sales and lost sales are:
\[
S_t=\min(X_t,D_t),\qquad U_t=(D_t-X_t)^+.
\]
Ending inventory is \(I_{t+1}=X_t-S_t\). For \(L>0\), an order placed in t enters the pipeline for arrival at t+L. The order is paid immediately:
\[
C_t^+=C_t-ku_t-cq_t.
\]
After sales and holding cost:
\[
C_{t+1}=C_t^++pS_t-hI_{t+1}.
\]
The order constraint is \(cq_t\leq C_t-ku_t-R_{\min}\), and orders arriving after the final period are prohibited. Holding charges are deducted even if they exceed remaining cash; negative cash therefore represents an implicit unpaid operating liability/overdraft. The model imposes no interest or borrowing limit on that liability, while procurement and information purchases remain restricted to non-negative available cash. This asymmetric financing assumption is a limitation and must be stress-tested before interpreting liquidity results.

## 5. Objective

For terminal inventory recovery fraction \(\rho\in[0,1]\), the simulated terminal objective is:
\[
W_{T+1}=C_{T+1}+\rho cI_{T+1}.
\]
The research objective is to compare policies on expected terminal wealth, fill rate, lost sales, procurement expenditure, holding cost, information expenditure, and cash-constraint frequency:
\[
\max_{\pi}\;\mathbb E_\pi[W_{T+1}],
\]
subject to the cash and non-negative-order constraints. The current code evaluates a transparent rolling policy by Monte Carlo; it is not an exact global solution of the Bellman equation.

## 6. Endogenous information rule

At each period, the model estimates the expected value of a sample using a Gamma-Poisson Bayesian newsvendor experiment with underage cost equal to lost contribution margin and overage cost based on procurement plus holding exposure. Information is acquired only when estimated net value of information is positive and the cash budget can fund it. The posterior is then updated with the realised sample before replenishment.

This is an explicit, testable information-acquisition heuristic. It is not an optimal stopping theorem. Sensitivity analysis should vary prior parameters, sample size, information cost, service level, lead time, and capital.

## 7. Evaluation design and interpretation

Use paired random seeds for the information-enabled and information-disabled policies so both experience the same latent demand environment. Report means and dispersion across replications, not only the best run. The model-generated latent demand, stockouts, costs, and terminal wealth are simulated quantities. A sales-history dataset without stock-on-hand and stockout records cannot identify unconstrained demand or validate realised business savings.

## 8. Core assumptions to challenge in later work

1. Stationary latent demand rate within an episode
2. Conditional Poisson daily demand
3. Gamma prior and conditionally independent observations
4. Information samples are unbiased and independent conditional on the latent rate
5. Fixed lead time and deterministic unit economics
6. Lost sales rather than backorders
7. No supplier minimums, capacity limits, or credit terms

The simulator now also supports an overdispersed negative-binomial daily demand process. It retains the same Gamma-distributed latent mean but adds conditional day-to-day variation using a negative-binomial distribution with user-specified dispersion. The information policy continues to use Gamma-Poisson updating in this alternative environment, deliberately creating likelihood misspecification. This is a robustness stress test, not a claim that the negative-binomial process is empirically superior. The Markov experiment similarly leaves the policy's demand belief stationary while the data-generating process switches regimes. Paid samples reflect the current regime, but the update still treats observations as draws from one stationary rate. The comparison therefore measures the cost or benefit of this specified policy under regime misspecification, not the performance of a hidden-Markov filter. The next research extension should compare this stationary baseline with regime-switching or time-varying demand and assess robustness under misspecified priors.


## 9. Regime-shift robustness extension

The simulator now supports a deterministic demand step shock. From a specified day onward, the data-generating Poisson rate is multiplied by a positive factor while the policy's stationary Gamma-Poisson belief continues to update from uncensored observations. This intentionally creates a model-misspecification experiment: the policy does not receive advance notice of the shock.

The web API exposes a four-environment stress suite:
1. Baseline demand and opening liquidity
2. A 50% demand increase from the horizon midpoint
3. A 50% reduction in opening cash
4. The combined demand and liquidity shock

Each environment compares the information-enabled and no-paid-information policies using paired random seeds. These are designed stress scenarios, not probabilistic forecasts of future events. Report terminal wealth, fill rate, lost sales, information spend and cash-constraint days together; no single metric is sufficient to establish policy superiority.


## 10. Paired effect estimation and Monte Carlo uncertainty

The dynamic experiment endpoint additionally reports the paired mean difference for each outcome, defined as the information-enabled policy minus the no-paid-information policy. A non-parametric percentile bootstrap resamples replication IDs, retaining the matched policy outcomes within each replication. The reported 95% interval is therefore based on paired Monte Carlo replications rather than treating the two policy samples as independent.

Interpretation depends on the metric: a positive terminal-wealth or fill-rate difference favours information acquisition, while a negative lost-sales difference favours it. Cost metrics require the opposite direction. An interval spanning zero indicates that this simulation run does not clearly resolve the sign of the average paired effect at the stated interval level; it does not establish equivalence.

These intervals quantify simulation error conditional on the chosen model, parameter values, randomisation design and replication count. They do not capture uncertainty about whether the model represents a real business, parameter-estimation error from historical data, or uncertainty in the assumed costs and constraints. Increase replications and vary assumptions before drawing research conclusions.


## 11. Multi-product shared-capital allocation extension

The Portfolio Lab estimates each selected product's daily demand mean and sample variance from calendar-day aggregated sales. Zero-sale days are inserted within each product's observed date range. Lead-time demand is approximated using a Poisson distribution when variance does not exceed the mean, and otherwise a moment-matched negative-binomial distribution.

For each product, the marginal expected contribution of the next unit is estimated from its probability of being sold before the lead-time demand threshold, its selling price, salvage value, holding cost, and procurement cost. One shared cash pool is allocated iteratively to the currently highest positive expected marginal contribution per unit of cash. Marginal values are recalculated after every unit as the stock position increases.

This is a transparent greedy heuristic. With heterogeneous unit costs it is not guaranteed to find the exact global integer-programming optimum. It also assumes independent daily demand increments and stable product-level mean and variance over the lead-time window. The data cannot reveal latent demand during historical stockouts. User-entered costs, prices, stock, lead times and salvage assumptions materially affect the output. The estimated contribution and stockout probabilities are model outputs, not observed profit or validated savings.


## 12. Portfolio capital sensitivity frontier

The portfolio API evaluates the same product catalogue at five working-capital budgets: 50%, 75%, 100%, 125% and 150% of the supplied base budget. Each frontier point uses the same marginal-value allocation rule with a bounded 1,000-unit search cap to keep response time predictable. The primary allocation uses the larger default search cap.

The frontier reports capital deployed and remaining, units ordered, number of products funded, and modelled expected marginal contribution. It is a conditional sensitivity analysis: it shows how the specified model responds to alternative cash budgets while holding the sales-derived demand moments and user-entered product economics fixed. It is not a causal estimate of the return from adding capital.


## 13. Supplier reliability and procurement constraints

The Portfolio Lab extends lead-time demand with a two-point supplier-arrival mixture. A user-specified reliability parameter (r) is interpreted as the probability that an order arrives on the stated lead-time day. With probability (1-r), the order arrives after an additional user-specified delay (d). Conditional demand during each lead-time case is represented with the same moment-matched Poisson or negative-binomial family used in the portfolio baseline. The survival probability used in marginal contribution and stockout calculations is the weighted mixture of the on-time and delayed cases.

The first purchase for each SKU must satisfy its minimum order quantity (MOQ). Subsequent units can be allocated incrementally. A per-cycle supplier capacity cap prevents allocation above the entered quantity. The shared-capital heuristic compares the expected marginal contribution per unit of cash, including the initial MOQ block as one indivisible decision.

Reliability, delay, MOQ and capacity are user-entered procurement assumptions. They are not inferred from sales transactions and should be calibrated from purchase-order and goods-receipt records before operational use. The two-point delay model does not represent a full empirical lead-time distribution, correlated supplier failures, partial deliveries, expediting, or supplier substitution. The algorithm remains a greedy heuristic rather than an exact mixed-integer optimisation solution.


## 14. Supplier reliability sensitivity

The Portfolio Lab evaluates the submitted supplier reliability assumptions and two deterministic relative reductions (20% and 40%), holding demand moments, delay days, unit economics, MOQ, capacity and working capital fixed. Each scenario reruns the same bounded allocation heuristic and reports capital deployed, remaining cash, units ordered, modelled expected marginal contribution and the unweighted mean of product-level lead-time stockout probabilities.

This is a local sensitivity experiment, not a forecast that supplier reliability will fall by those amounts. The product-level mean risk is not weighted by sales volume or financial exposure. The results should be interpreted alongside the per-product allocation table, and the assumptions should be calibrated from dated purchase orders and goods-receipt records.


## 15. Supplier performance estimation from purchase-order records

The Supplier Intelligence workspace accepts completed purchase-order records with supplier identifier, order date, promised delivery date and actual receipt date. It calculates the observed on-time share, actual calendar-day lead-time mean, median, standard deviation and 90th percentile, plus the mean and 90th percentile of delay among late orders.

To reduce extreme estimates from very small samples, the displayed reliability estimate uses a Beta-Binomial update with a Beta prior whose mean is 90% and whose strength is 10 completed orders. For supplier (j), with (s_j) on-time orders among (n_j) completed orders, the posterior mean is ((s_j+9)/(n_j+10)). The prior is visible in the interface and results; users should test alternative priors when samples are small.

Saved estimates are stored in the user's browser local storage and can be selected by supplier in Portfolio Lab. When selected, the posterior reliability and the ceiling of mean delay among late orders populate the supplier reliability and delay assumptions sent to the allocation engine. Product promised lead time, costs, MOQ, capacity and inventory remain separately specified. The import currently assumes one row per completed PO; it does not handle partial receipts, open orders, quantity-weighted service levels, or product-specific supplier relationships without a correct supplier-to-SKU mapping. Local browser storage is not a shared supplier database.


## Exponentially discounted Bayesian learning

The simulator accepts a posterior discount factor delta in (0, 1]. At the start of each day, accumulated evidence is discounted toward the original Gamma prior:

- shape_t = prior_shape + delta × (shape_(t-1) - prior_shape)
- rate_t = prior_rate + delta × (rate_(t-1) - prior_rate)

New information samples and uncensored demand observations are then added using the existing Gamma-Poisson update. delta = 1 exactly recovers the stationary update. Smaller values reduce the influence of older observations and can improve adaptation after persistent shifts, but can also increase estimation noise in stable environments. It is a tunable forgetting-factor heuristic, not a fully specified hidden-Markov filter or a proven optimal learning rule. The regime experiment records the value used; sensitivity runs should compare a pre-declared grid and preserve paired replication rows.
