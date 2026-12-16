# INVENTRA premium frontend

The original Streamlit research workbench remains at the repository root. The premium web application is being developed separately in \`web/\`, while the FastAPI adapter in \`backend/\` exposes the existing Python research engine.

## Run locally

### API
\`\`\`bash
python -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt
uvicorn backend.main:app --reload --port 8000
\`\`\`

### Web
\`\`\`bash
cd web
npm install
NEXT_PUBLIC_INVENTRA_API_URL=http://localhost:8000 npm run dev
\`\`\`

Open http://localhost:3000. The API health endpoint is http://localhost:8000/health.

## Current implementation status

- Premium dark command-centre UI and five workspaces.
- CSV/XLSX inspection and column mapping through the API.
- Daily demand aggregation and rolling-origin comparison of the six existing forecasting methods.
- Research limitations are shown explicitly; capital, stock-on-hand and service level are not fabricated from sales data.
- Existing Streamlit research app and model files remain intact.

Authentication, persistent tenant storage, ERP integrations, billing, production deployment hardening and live inventory feeds are not implemented yet. Do not use demo metrics as real business results.
