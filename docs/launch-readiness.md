# INVENTRA launch-readiness review

**Review date:** 19 December 2026  
**Production URL:** https://inventra-beta-seven.vercel.app  
**Reviewed production commit:** `5e07d85a7e8f6898b73b6a6ccaa3580629d13d1e`

## Release decision

**Status: hosted research prototype is operational; commercial SaaS launch is not approved.**

The hosted application and API are reachable, the production deployment is READY, and the production health endpoint reports the reviewed commit. This confirms deployment health only. That establishes deployment health, not security certification, forecast accuracy, or readiness to process confidential customer data.

Use the current release for controlled demonstrations and research with synthetic, public, or appropriately anonymised data. Do not market it as a validated inventory optimiser, promise savings or service levels, or use it as the sole basis for material purchasing decisions.

## Verified in this review

- Production deployment state: READY; production alias includes `inventra-beta-seven.vercel.app`.
- `GET /api/health`: HTTP 200 and reports commit `5e07d85a7e8f6898b73b6a6ccaa3580629d13d1e`.
- `GET /sitemap.xml`: HTTP 200; all generated canonical URLs use `https://inventra-beta-seven.vercel.app`.
- `GET /robots.txt`: HTTP 200; the sitemap directive points to `https://inventra-beta-seven.vercel.app/sitemap.xml`.
- The production deployment for the sitemap/robots correction is READY. The current production alias now serves the exact reviewed commit `5e07d85a7e8f6898b73b6a6ccaa3580629d13d1e`.
- Latest live smoke test against the exact production commit: all 18 public routes returned HTTP 200.
- Live synthetic CSV checks: `POST /api/inspect` and `POST /api/analyze` returned HTTP 200; analysis returned eight forecast-method result rows and a separate final-holdout result. The smoke suite also verified duplicate field mappings are rejected with HTTP 400, a four-replication paired Dynamic Lab experiment returns both policies, the Research Package ZIP contains a manifest and paired replication exports, cross-SKU analysis returns three SKU summaries, demand calibration returns a chronological training/test split, portfolio allocation returns three product allocations and a five-point capital frontier, and supplier analysis correctly excludes a deliberately invalid-date record.
- Python suite on the merged source: 196 tests passed in a Vercel Python 3.13 sandbox after installing backend requirements and test dependencies. Python bytecode compilation passed. GitHub Actions test and validation workflows for this production commit both completed successfully.
- The PR #62 production build completed successfully: Next.js compiled, lint/type checks passed, all 18 static pages generated and deployment completed. Shared first-load JavaScript is approximately 103 kB.
- Dependency audit initially identified a high-severity PostCSS advisory through Next.js. PR #57 merged the PostCSS fix, adding a direct PostCSS dependency and pinning the transitive dependency to `^8.5.35`. The candidate branch passed `npm audit` with zero reported vulnerabilities; the merged production deployment is READY and the health endpoint reports the exact merged commit.
- Browser-level visual and interaction testing has not been completed.
- The latest production build completed and Vercel reported a 228.53 MB deployment bundle warning. The current release also adds the reproducible research experiment-log CSV template at `docs/experiment-log-template.csv`. Shared first-load JavaScript is approximately 103 kB; the deployment bundle warning remains under investigation.

## Outstanding verification and launch blockers

### Verification still outstanding

- Complete manual browser interaction, mobile layout, keyboard and screen-reader QA; prior attempts did not establish successful browser-based testing.
- Investigate the 228.52 MB deployment bundle warning. The build succeeds, but the warning has not been resolved.
- Refresh this review whenever a new production commit is released.

## Launch blockers before accepting customer data or payments

| Area | Current state | Required before commercial launch |
| --- | --- | --- |
| Identity and access | No application authentication or role model documented | Add verified sign-in, account recovery, roles, session controls and administrative access review |
| Tenant isolation | No tenant boundary or per-customer authorisation layer | Add tenant-scoped data access and automated cross-tenant isolation tests |
| Persistence and deletion | Upload processing is in memory; some workbench records are browser-local | Define approved persistence, retention, backup, export and deletion behaviour; test deletion end to end |
| Privacy and legal | Privacy notice and terms are explicitly drafts | Identify the operating entity and contact; obtain qualified legal review; publish retention, subprocessors, user rights, jurisdiction and contract terms |
| Security | No completed independent security review | Threat model uploads and APIs; add rate limiting, abuse controls, dependency scanning, secrets review, security headers/CSP review and independent testing |
| Payments | Checkout is intentionally disabled | Select and verify a merchant, define pricing/tax/refunds/cancellation, and test payment webhooks and entitlement enforcement before enabling checkout |
| Monitoring and support | Basic health endpoint exists; full operational monitoring/support commitments are not established | Add error monitoring, alert ownership, incident process, uptime monitoring, support route and recovery runbook |
| Forecast/model validation | Synthetic and historical research tests exist; no broad customer-grade validation claim | Evaluate across multiple real, permissioned datasets and SKUs using frozen rolling-origin holdouts; publish limitations and calibration evidence |
| Accessibility and UX | Production build passes; manual browser QA incomplete | Complete keyboard, screen-reader, mobile, empty/error/loading-state and cross-browser testing |
| Deployment size | Build succeeds with a 228.52 MB warning | Identify largest bundled dependencies, exclude non-runtime assets, and set an agreed size budget |

## Changes in the latest release

PR #62 added a three-step guided onboarding flow and simplified the workspace's primary navigation. Its six PR checks passed before merge. The live smoke test confirms route availability and the main synthetic upload/analysis API path; it does not replace browser-based visual or interaction QA.

## Safe pilot operating rules

1. Use synthetic, public, or anonymised datasets only until the privacy and security gates above are closed.
2. Do not upload personal data, credentials, payment information, trade secrets or confidential customer records.
3. Treat forecasts, stockout probabilities, supplier posteriors and suggested orders as conditional model outputs, not guarantees.
4. Verify model inputs and calculations independently before acting on a procurement recommendation.
5. Keep paid checkout disabled. Do not publish invented reviews, customer logos, usage counts or performance claims.
6. Make pilot scope, data handling, support expectations and the research-prototype status explicit to every participant.

## Release procedure

For each release candidate:

1. Run the complete Python test suite on Python 3.12 and compile all backend modules.
2. Run the Next.js production build on the supported Node runtime and `npm audit`.
3. Run `INVENTRA_BASE_URL=<candidate-url> INVENTRA_EXPECTED_COMMIT=<candidate-sha> python scripts/launch_smoke.py` against the candidate deployment. This checks all public routes plus synthetic upload inspection and forecast analysis. Run the supplier, portfolio, dynamic and research-export API integration tests in CI as additional coverage.
4. Run a route sweep and browser-based interaction/accessibility checks.
5. Inspect Vercel build and runtime logs; resolve errors and review bundle warnings.
6. Verify the deployed health response reports the exact candidate commit before announcing the release.
7. Keep the previous known-good deployment available for rollback.

## Product integrity

The homepage's customer-proof section correctly states that verified reviews are not published yet. Keep it that way until real pilot participants provide permissioned feedback. Keep checkout disabled until the payment and legal gates are complete. The purchase-order workbench is a local planning aid, not a supplier-connected order transmission system.

This review is a technical release assessment, not legal advice, a security certification, or a guarantee of model performance.
