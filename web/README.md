# INVENTRA web application

The premium Next.js interface and FastAPI research engine are deployed together as Vercel Services. The backend runs in a Vercel container to support the scientific Python stack.

**Live prototype:** https://inventra-hackeraw012-3200.vercel.app

## Local development

Install the Python dependencies from the repository root:

```bash
python -m pip install -r requirements.txt
uvicorn backend.main:app --reload --port 8000
```

In a second terminal:

```bash
cd web
npm install
NEXT_PUBLIC_INVENTRA_API_URL=http://localhost:8000/api npm run dev
```

Open http://localhost:3000. The API health check is http://localhost:8000/api/health.

In the deployed app, the frontend defaults to the same-origin `/api` route. No public API URL or CORS configuration is needed.

## Included prototype workflows

- CSV/XLS/XLSX upload, column detection and product selection.
- Daily demand aggregation and six-method rolling-origin forecast comparison.
- Demand-shift diagnostics, weekday profile and demand distribution.
- Cash-constrained procurement policy selection using a development/validation/final-holdout split.
- Gamma-Poisson reorder-point and simulated value-of-information analysis.
- Explicit warnings separating observed sales from simulated inventory outcomes.

## Upload constraints

The API currently accepts uploads up to 4 MB. CSV files are gzip-compressed in the browser before transfer. Excel files are not compressed by the browser, so large workbooks should be filtered to the required product and exported as CSV before upload. The selected product's transactions must retain their date, product identifier and quantity columns.

## Scope and limitations

This is a research prototype, not a production SaaS product. Uploads are processed in memory and are not persisted. It has no authentication, multi-tenant isolation, database, billing, ERP integration or live inventory feed. Outputs depend on user-entered assumptions; sales history does not reveal actual stock on hand, stockouts, supplier lead times or procurement costs. Do not present simulated outcomes as observed savings or guaranteed recommendations.
