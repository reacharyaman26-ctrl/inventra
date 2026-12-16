# INVENTRA Stage 2 deployment

## Architecture
- Next.js frontend: Vercel
- Python research API: Render
- Existing Streamlit workbench: retained at the repository root and not overwritten

## 1. Deploy the API on Render
1. Connect the GitHub repository \`reacharyaman26-ctrl/inventra\` to Render.
2. Create a Blueprint from the repository so Render reads \`render.yaml\`, or create a Python web service manually.
3. The service root is the repository root.
4. Build command: \`pip install -r backend/requirements.txt\`
5. Start command: \`uvicorn backend.main:app --host 0.0.0.0 --port $PORT\`
6. Health check: \`/health\`
7. Set \`INVENTRA_CORS_ORIGINS\` to the exact Vercel frontend origin, without a trailing slash.

## 2. Deploy the frontend on Vercel
1. Import the same GitHub repository into Vercel.
2. Set the project root directory to \`web\`.
3. Framework preset: Next.js.
4. Set \`NEXT_PUBLIC_INVENTRA_API_URL\` to the deployed Render service URL, without a trailing slash.
5. Deploy.

## 3. Complete the CORS connection
After Vercel assigns the production domain, return to Render and set \`INVENTRA_CORS_ORIGINS\` to that exact domain (for example, \`https://your-project.vercel.app\`). Redeploy the API.

## 4. Verify
- Open \`https://YOUR-API/health\` and confirm the JSON status is \`ok\`.
- Open the Vercel URL, import a CSV or Excel file, map the date/product/quantity fields, and run analysis.
- Run procurement optimisation and the Bayesian capital analysis with explicitly supplied assumptions.

## Environment templates
- Frontend: \`web/.env.example\`
- Backend: \`backend/.env.example\`

## Current limits
This preview does not include authentication, multi-tenant access controls, persistent file storage, database-backed saved workspaces, ERP integrations, payment processing, audit logging, or production security review. Uploaded files are processed in memory. Do not upload confidential customer data. Use synthetic or non-sensitive test data until a security and privacy review is completed.
