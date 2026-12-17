# INVENTRA deployment architecture

## Vercel services

INVENTRA uses one Vercel project with two services:

- web: the Next.js application under web/
- backend: the FastAPI application at backend/main.py, built with Vercel's native Python runtime

The backend is intentionally not configured as a container service. Native FastAPI avoids the Vercel Container Registry image-push path that previously blocked production deployments when the repository image quota was full.

The backend service root is the repository root because backend/main.py imports the shared research engines from root-level Python modules. The service excludes frontend output, tests, documentation, Git metadata and the Streamlit entrypoint from its function bundle.

The root requirements.txt retains the Streamlit dependencies and adds the FastAPI upload dependencies required by the native backend runtime. backend/requirements.txt remains the dedicated dependency list for local backend development and CI.

## Routing

Top-level Vercel rewrites send /api and /api/* to the FastAPI service. The FastAPI routes retain their /api/... prefixes. All other paths are routed to the Next.js service.

## Runtime considerations

- Uploaded datasets are processed in memory; the API does not persist uploads.
- The Python function bundle must remain below Vercel's function bundle size limit. Keep excludeFiles current as the repository grows.
- The backend imports NumPy, pandas and SciPy. Validate cold starts, memory use, execution duration and upload handling in a Vercel preview before promoting this architecture to production.
- This migration removes the container image registry dependency; it does not itself prove that the application is live or that every endpoint meets production latency requirements.

## Verification

CI checks the Vercel service configuration, compiles Python modules, runs the API/engine test suite and builds the Next.js frontend. A preview deployment should then be exercised through /api/health, /api/docs and a representative CSV upload before production promotion.


## Upload processing limits

The API enforces explicit transfer and expansion limits before parsing uploaded datasets:

- Maximum uploaded transfer size: 4 MiB.
- Maximum expanded gzip CSV size: 32 MiB. The server reads at most one byte beyond this limit before rejecting the upload, rather than fully decompressing an unbounded stream.
- Maximum XLSX archive expansion: 32 MiB across all ZIP members.
- Maximum XLSX archive member count: 1,000.
- Legacy XLS workbooks remain subject to the 4 MiB transfer cap; they are not ZIP archives and do not receive the XLSX member-count check.

These are resource-protection limits, not a guarantee that every file below the limits will parse successfully. Parsing errors return a client error, and limit violations return HTTP 413. Keep the browser-side compression guidance aligned with these server-side limits.
