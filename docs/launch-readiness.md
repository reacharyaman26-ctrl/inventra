# INVENTRA launch-readiness review

**Review date:** 20 December 2026  
**Production URL:** https://inventra-beta-seven.vercel.app  
**Current production commit:** `2da0bd32cb4134ea7a216440181483f74593bc0f`  
**Application code audited:** `8c3a1b3e181f39eb7a289dbf99e023bb625acee5`

## Release decision

**Status: hosted research prototype is operational; commercial SaaS launch is not approved.**

The hosted application and API are reachable, the production deployment is READY, and the production health endpoint reports the reviewed commit. This confirms deployment health only. It does not establish security certification, forecast accuracy, or readiness to process confidential customer data.

Use the current release for controlled demonstrations and research with synthetic, public, or appropriately anonymised data. Do not market it as a validated inventory optimiser, promise savings or service levels, or use it as the sole basis for material purchasing decisions.

## Verified in this review

- Production deployment state: READY; the production alias `inventra-beta-seven.vercel.app` is assigned to the reviewed release.
- `GET /api/health`: HTTP 200 and reports commit `2da0bd32cb4134ea7a216440181483f74593bc0f`.
- All 18 public website and API routes in `scripts/launch_smoke.py` returned HTTP 200 on the exact production commit.
- Nine synthetic API integration checks passed: upload inspection; eight-method forecast analysis with a separate chronological final holdout; duplicate-column mapping rejection; paired Dynamic Lab experiment; research-package ZIP manifest and paired exports; three-SKU analysis; chronological demand calibration; portfolio allocation with capital frontier; and supplier analysis excluding an invalid-date record.
- Python test suite on the exact merged source: **199 tests passed** in a Vercel Python 3.13 sandbox; bytecode compilation passed. One non-failing Starlette deprecation warning was emitted because the test client currently uses `httpx`.
- GitHub Actions workflows `INVENTRA validation` and `INVENTRA tests` both completed successfully for the reviewed commit. These workflows compile the code, run the Python suite, and build the Next.js frontend.
- Production deployment build completed successfully; Next.js compiled, lint/type checks passed, and all 18 static pages were generated.
- The dependency audit fix from PR #57 remains in the deployed source. The candidate branch passed `npm audit` with zero reported vulnerabilities at that time; a fresh local npm audit was not run during this review because the audit sandbox did not have Node/npm installed.
- A 30-minute production runtime-log query returned no error/fatal entries. This is a limited lookback, not continuous monitoring or proof that no errors ever occur.
- Browser-level visual and interaction testing has not been completed.
- Vercel reported a **228.53 MB deployment bundle warning**. The build succeeds, but the warning remains under investigation. Shared first-load JavaScript was previously measured at approximately 103 kB.

## Outstanding verification and launch blockers

### Verification still outstanding

- Complete manual browser interaction, mobile layout, keyboard and screen-reader QA.
- Investigate the 228.53 MB deployment bundle warning.
- Add automated browser-level tests for core upload, analysis, navigation and error states.
- Refresh this review whenever a new production commit is released.

## Launch blockers before accepting customer data or payments

| Area | Current state | Required before commercial launch |
| --- | --- | --- |
| Identity and access | No application authentication or role model | Add verified sign-in, account recovery, roles, session controls and administrative access review |
| Tenant isolation | No tenant boundary or per-customer authorisation layer | Add tenant-scoped data access and automated cross-tenant isolation tests |
| Persistence and deletion | Upload processing is in memory; some workbench records are browser-local | Define approved persistence, retention, backup, export and deletion behaviour; test deletion end to end |
| Privacy and legal | Privacy notice and terms are explicitly drafts | Identify the operating entity and contact; obtain qualified legal review; publish retention, subprocessors, user rights, jurisdiction and contract terms |
| Security | No completed independent security review | Threat model uploads and APIs; add rate limiting, abuse controls, dependency scanning, secrets review, security headers/CSP review and independent testing |
| Payments | Checkout is intentionally disabled | Select and verify a merchant, define pricing/tax/refunds/cancellation, and test payment webhooks and entitlement enforcement before enabling checkout |
| Monitoring and support | Basic health endpoint exists; full operational monitoring/support commitments are not established | Add error monitoring, alert ownership, incident process, uptime monitoring, support route and recovery runbook |
| Forecast/model validation | Synthetic tests exist; actual user dataset experiment is pending | Evaluate across multiple real, permissioned datasets and SKUs using frozen rolling-origin holdouts; publish limitations and calibration evidence |
| Accessibility and UX | Production build and route checks pass; manual browser QA incomplete | Complete keyboard, screen-reader, mobile, empty/error/loading-state and cross-browser testing |
| Deployment size | Build succeeds with a 228.53 MB warning | Identify largest bundled dependencies, exclude non-runtime assets, and set an agreed size budget |

## Safe pilot operating rules

1. Use synthetic, public, or anonymised datasets only until the privacy and security gates above are closed.
2. Do not upload personal data, credentials, payment information, trade secrets or confidential customer records.
3. Treat forecasts, stockout probabilities, supplier posteriors and suggested orders as conditional model outputs, not guarantees.
4. Verify model inputs and calculations independently before acting on a procurement recommendation.
5. Keep paid checkout disabled. Do not publish invented reviews, customer logos, usage counts or performance claims.
6. Make pilot scope, data handling, support expectations and the research-prototype status explicit to every participant.

## Release procedure

For each release candidate:

1. Run the complete Python test suite on the production Python runtime and compile all backend modules.
2. Run the Next.js production build and dependency audit on the supported Node runtime.
3. Run `INVENTRA_BASE_URL=<candidate-url> INVENTRA_EXPECTED_COMMIT=<candidate-sha> python scripts/launch_smoke.py` against the candidate deployment.
4. Run browser-based interaction and accessibility checks.
5. Inspect Vercel build and runtime logs; resolve errors and review bundle warnings.
6. Verify the deployed health response reports the exact candidate commit before announcing the release.
7. Keep the previous known-good deployment available for rollback.

## Product integrity

The homepage's customer-proof section correctly states that verified reviews are not published yet. Keep it that way until real pilot participants provide permissioned feedback. Keep checkout disabled until the payment and legal gates are complete. The purchase-order workbench is a local planning aid, not a supplier-connected order transmission system.

This review is a technical release assessment, not legal advice, a security certification, or a guarantee of model performance.
