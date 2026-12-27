# Demo and verification guide

Use the fictional sample data and a dedicated demo account. Never display `.env`, API keys, passwords, personal email addresses or private datasets in a recording.

## Suggested three-minute portfolio demo

| Time | Action |
|---|---|
| 0:00–0:25 | Introduce the problem: users need SQL skills to explore relational data. Show QueryMind's chat home and Schema Explorer. |
| 0:25–1:10 | Ask for top completed revenue customers, expand SQL and inspect the resulting table. Follow up with customers from Mumbai. |
| 1:10–1:40 | Ask for monthly completed sales trends in a new chat. Show the line chart and locally derived insights. |
| 1:40–2:10 | Upload the included demo CSV, switch source and query revenue by city. |
| 2:10–2:35 | Export the result, show saved conversation history and query analytics. |
| 2:35–3:00 | Describe security controls, Docker Compose deployment and automated tests. End with GitHub repository. |

Record the real application on http://127.0.0.1:8080 (Docker) or the Vite development URL. A demo video can be shared as a separate portfolio link; no paid hosting is necessary.

## Verify sample data

The fictional dataset in `database/sample_data.sql` contains 8 customers and 3 Mumbai customers. Completed revenue uses quantity multiplied by the price recorded in each order item, restricted to completed orders.

| Month | Completed revenue |
|---|---:|
| 2025-03 | 168,500 |
| 2025-04 | 84,000 |
| 2025-05 | 93,000 |

These values can be verified independently from the committed SQL sample data. Follow-up filters alter the result; start a new conversation for the all-customer monthly totals.

## Tests

From the repository root:

```powershell
python -m unittest scripts.test_docker_setup
docker compose --env-file .env.docker ps
docker compose --env-file .env.docker exec frontend nginx -t
docker compose --env-file .env.docker exec backend python verify_container.py
docker compose --env-file .env.docker exec backend python verify_security.py
```

The live security verifier uses uniquely named temporary accounts and cleans them up, checks access restrictions and validates prohibited SQL without executing it against the business database.

For automated backend tests in the native Windows environment:

```powershell
cd backend
.\venv\Scripts\python.exe -m pytest -q
```

For the frontend production build:

```powershell
cd frontend
npm.cmd ci
npm.cmd run build
```

Optional Playwright browser regression tests: start Vite and run from the root in a second terminal. The fixtures do not call Groq or use a live database.

```powershell
python -m pip install playwright
python -m playwright install chromium
$env:QUERYMIND_UI_URL = "http://127.0.0.1:5173"
python frontend/tests/ui_smoke.py
```

Set the URL to the actual Vite port. Fixture-based tests are a complement to, not a replacement for, live data and LLM checks.

To regenerate the README interface images, start Vite and use the same Playwright setup:

```powershell
python frontend/tests/capture_portfolio.py
```

This script uses controlled, fictional API responses based on the committed sales sample and saves screenshots to `docs/screenshots/`. Screenshot timing and model responses are illustrative fixtures, not measurements of live service performance.
