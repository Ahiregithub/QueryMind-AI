# QueryMind-AI
AI-powered conversational database assistant. Phase 1: project foundation.

## Windows setup

Prerequisites: Python 3.12, Node.js 24, MySQL 8.4.
Run database/schema.sql and then database/sample_data.sql once as a database administrator.
Create dedicated accounts using MySQL:
```sql
CREATE USER 'querymind_reader'@'localhost' IDENTIFIED BY RANDOM PASSWORD;
GRANT SELECT ON querymind_sales.* TO 'querymind_reader'@'localhost';
CREATE USER 'querymind_app_user'@'localhost' IDENTIFIED BY RANDOM PASSWORD;
GRANT SELECT, INSERT, UPDATE, DELETE ON querymind_app.* TO 'querymind_app_user'@'localhost';
```
Save returned passwords privately in backend/.env, copied from .env.example. Never commit it.

Backend (PowerShell):
```powershell
cd backend
py -3.12 -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
# Edit .env before verifying
python verify_db.py
python -m pytest
python -m uvicorn app.main:app --reload --port 8000
```

Frontend (separate PowerShell terminal, from project root):
```powershell
cd frontend
npm install
npm run dev
```
Open http://127.0.0.1:5173. The health screen should confirm API connectivity.
Phase 2 will implement application schema, authentication, and database services.

## Phase 2 — Authentication and schema explorer

The Phase 2 server provides account registration, sign-in, token-authenticated
database status and dynamic schema inspection. The React verification screen
has been replaced with an account form and a schema explorer. Access tokens
stay in memory; refreshing the browser requires signing in again. The
configured business database is shared by this development instance, not yet
a multi-tenant database connection manager. Use it only with authorized local
sample data.

1. In MySQL as administrator, run `SOURCE C:/Users/Admin/Desktop/QueryMind-AI/database/app_schema.sql;`.
   Adjust the prefix to your local project path. This creates the five
   application tables, without giving the runtime account DDL privileges.
2. Create the two dedicated accounts using the commands above if not already
   created. Store their generated passwords securely.
3. From the activated backend environment, run:
   ```powershell
   python -m pip install -r requirements.txt
   python setup_env.py
   python verify_db.py
   python -m pytest -q
   python -m uvicorn app.main:app --reload --port 8000
   ```
4. In the frontend, run `npm.cmd run dev`. Open the local Vite URL,
   create an account, and sign in. You should see the four business tables.
   Never use your MySQL password as your QueryMind account password.

API documentation: http://127.0.0.1:8000/docs

- POST /api/auth/register
- POST /api/auth/login
- GET /api/auth/me
- GET /api/database/status
- GET /api/database/schema

Automated tests exercise authentication, password hashing, schema metadata and
authorization with isolated SQLite databases. Verify live MySQL connectivity
and privileges locally before moving to the AI phase. The SQL generator and
chat engine are not yet implemented.

## Phase 3 — Natural language SQL

1. Pull the latest code and install backend dependencies and frontend
   dependencies (`npm.cmd ci`).
2. Create an API key in https://console.groq.com/keys and configure
   `GROQ_API_KEY` privately in `backend/.env`. The default model is
   `openai/gpt-oss-120b`; select a supported model for your Groq account.
   Do not commit keys.
3. Start both servers. Sign in, open AI Chat, and ask:
   "Show top 5 customers by completed revenue."
4. The model receives your question and database schema metadata, not result
   rows or database passwords. Use only information authorized for transmission
   to Groq. Results come from the local database, after SQL AST validation,
   function/table allowlisting, a read-only privilege check and a time/row cap.

The initial chat performs independent queries, with SQL display, results and
charts. Persistent conversations, follow-up resolution and SQL self-correction
are reserved for Phase 4. The model's explanation describes its query plan;
the actual row count and tabular output come from execution. No live Groq API
call is performed by the automated tests. MySQL execution is tested with a
mocked connection; verify live MySQL behavior locally.
