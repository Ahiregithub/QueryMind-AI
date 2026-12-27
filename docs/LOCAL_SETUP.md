# Local setup and operations

The recommended zero-hosting-cost setup is Docker Compose using the instructions in [README](../README.md). It creates an independent MySQL service; it does not reuse the Windows database or its accounts. For local development without Docker follow this guide.

## Native Windows development

Prerequisites: Git, Python 3.12, Node.js 24 and a running MySQL 8.4 compatible server. Open PowerShell in the repository root. Use the MySQL command-line client as a database administrator (if `mysql` is unavailable in PATH, use the installed executable's full path). Run the following in the **MySQL monitor**, replacing the Git checkout path with your actual location:

```sql
SOURCE C:/path/to/QueryMind-AI/database/schema.sql;
SOURCE C:/path/to/QueryMind-AI/database/app_schema.sql;
SOURCE C:/path/to/QueryMind-AI/database/sample_data.sql;
CREATE USER 'querymind_app_user'@'localhost' IDENTIFIED BY RANDOM PASSWORD;
GRANT SELECT, INSERT, UPDATE, DELETE ON querymind_app.* TO 'querymind_app_user'@'localhost';
CREATE USER 'querymind_reader'@'localhost' IDENTIFIED BY RANDOM PASSWORD;
GRANT SELECT ON querymind_sales.* TO 'querymind_reader'@'localhost';
```

For a fresh local demo only; do not re-import sample data into an existing populated database. If users already exist, keep their credentials rather than recreate them. Copy generated passwords privately. The app account is not a database administrator.

### Backend

```powershell
cd backend
py -3.12 -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
.\venv\Scripts\python.exe setup_env.py
.\venv\Scripts\python.exe setup_connection_key.py
```

`setup_env.py` sets missing database passwords and creates a JWT secret. Open `backend/.env` privately, set a valid `GROQ_API_KEY` and supported `GROQ_MODEL`, and save. Do not screenshot or commit secrets. The default model is `openai/gpt-oss-120b`; confirm it is available in your Groq account.

```powershell
.\venv\Scripts\python.exe verify_db.py
.\venv\Scripts\python.exe -m pytest -q
.\venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

No virtual environment activation is required for these commands.

### Frontend

Open a second terminal in the repository root:

```powershell
cd frontend
npm.cmd ci
npm.cmd run dev
```

Open the URL printed by Vite (default `http://127.0.0.1:5173`). Leave both terminals open. If port 5173 is occupied, use `npm.cmd run dev -- --port 5174`. The development proxy targets the API on port 8000.

## Data sources

- **Default MySQL:** fictional sales data preloaded by the SQL scripts.
- **Additional MySQL:** create a dedicated SELECT-only account on the administrator-approved server; use Databases → Add connection. The application blocks system/application databases and arbitrary network endpoints.
- **PostgreSQL:** optional trusted, separately provisioned server with approved host/port and restricted read-only role in public. See [Phase 6a history](DEVELOPMENT_HISTORY.md#phase-6a--postgresql-and-native-sqlite-file-import) for role details. In Docker, localhost refers to the backend container; set an appropriate trusted endpoint explicitly before connecting. The provided Compose stack does not include PostgreSQL.
- **CSV/XLSX/SQLite:** supported upload formats are CSV, XLSX, DB, SQLITE and SQLITE3 with a 10 MB file cap and additional table/row/cell limits. SQLite file imports use a bounded snapshot and preserve supported basic table and key information, not all database objects.

## Troubleshooting

| Problem | Action |
|---|---|
| Docker command unavailable | Open Docker Desktop and verify `docker --version` and `docker compose version`. Install Linux/WSL 2 support if required. |
| Docker container unhealthy | Check `docker compose --env-file .env.docker ps` and relevant service logs. Do not share secret values. |
| Login says invalid credentials after switching to Docker | Docker uses a separate application database. Register a new account. |
| Port in use | Use an alternate Vite port or change only the host-side Docker port mapping. |
| Groq authentication or model error | Revoke exposed keys, configure a valid key/model in the appropriate local environment and restart. |
| Groq quota reached | Wait for the free quota reset; do not turn on paid usage unless explicitly desired. |
| MySQL access denied | Check the correct dedicated account and its password with `verify_db.py` or `verify_container.py`. Changing an environment file does not update existing database users. |
| Vite proxy refused | Confirm the development FastAPI server is still running at port 8000. |

## Stop and restart

Docker: `docker compose --env-file .env.docker down` stops the stack without deleting named volumes. Start again with `docker compose --env-file .env.docker up -d --wait`. Rebuild after updates with `up -d --build --wait`.

Do not use `down -v` unless intentionally deleting Docker data. Preserve encryption keys with backups; losing them prevents decryption of previously saved connection credentials. To update the Groq key/model, edit the relevant local environment file privately and restart the backend. For Docker use `docker compose --env-file .env.docker up -d --wait backend`.
