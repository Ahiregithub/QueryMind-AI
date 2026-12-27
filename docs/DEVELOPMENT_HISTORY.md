# Development history (archived)

> These phase-by-phase notes describe the project as it evolved. Some commands and limitations were superseded. Use the current [README](../README.md) and [local setup guide](LOCAL_SETUP.md) for installation.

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

Phase 3 introduced independent queries, with SQL display, results and charts. The model's explanation describes its query plan;
the actual row count and tabular output come from execution. No live Groq API
call is performed by the automated tests. MySQL execution is tested with a
mocked connection; verify live MySQL behavior locally.

## Phase 4 — Conversational intelligence

Pull the latest main branch, stop the running backend with Ctrl+C, and from
`backend` start it with `.\venv\Scripts\python.exe start_verified_backend.py`.
The existing application tables and environment file are reused; no migration
or dependency install is needed for this phase. Restart Vite if needed.

- Start a new chat and ask "Show top 5 customers by completed revenue."
- In the same chat ask "What about customers from Mumbai?" then
  "Show their monthly purchase trends."
- Refresh, sign in again, and reopen the chat from the sidebar.
- Start a new chat to verify it does not use the previous chat's context.

Conversation memory uses the most recent four turns (questions, SQL, plan
explanations and row counts, not result rows). Successful answers and
clarifications are saved with user ownership checks; unsuccessful questions
are not persisted. The application database stores a bounded result preview
(up to 100 rows and about 48 KB per saved response) and query performance
metadata. The sidebar shows the latest 100 conversations and the latest 50
turns upon reopening. Old results are snapshots, not re-executed SQL.
Only use data authorized for storage in the application database and
transmission to the configured LLM.

The repair loop allows at most two retries (`MAX_SQL_RETRIES`, 0–2).
Only recognized query statement errors can trigger repair; every attempt
passes through SQL validation and read-only checks. Permission failures,
timeouts and blocked SQL are not retried. Result summaries use actual row
counts and single-cell values rather than inventing insights.

Authenticated conversation endpoints: GET/POST /api/conversations and
GET /api/conversations/{id}. POST /api/chat accepts a conversation_id; omit it
to start a new chat. Test using `python -m pytest -q`. Automated tests use
isolated SQLite application storage and mock Groq/MySQL query calls; live
follow-up and persistence verification is required on your local instance.

## Phase 5a — Connect additional MySQL databases

This increment adds a Databases tab, per-user saved MySQL connections,
connection testing, and a database selector shared by chat and schema
exploration. Existing sample data and conversations still work. No new
application tables or packages are required.

1. Stop the API, pull the latest main branch, and in the backend folder run:

   ```powershell
   .\venv\Scripts\python.exe setup_connection_key.py
   .\venv\Scripts\python.exe start_verified_backend.py
   ```

   The setup script generates a separate Fernet encryption key in the existing
   private `backend/.env`; it will not overwrite an existing key. Keep a
   secure backup of the key and never commit it. Losing the key makes saved
   credentials unreadable. Never share passwords or keys in screenshots.

2. Open Vite, sign in, and select Databases. Add an existing MySQL database
   using a dedicated account. For example, if the administrator already has
   a database named `college`, create an account in the MySQL console:

   ```sql
   CREATE USER 'college_reader'@'localhost' IDENTIFIED BY RANDOM PASSWORD;
   GRANT SELECT ON college.* TO 'college_reader'@'localhost';
   ```

   Copy the returned password privately into the connection form. Do not
   grant write privileges or use root. The new account must have only SELECT
   on the target database (plus global USAGE). Test connection, save, select
   the database, then open Schema Explorer and AI Chat.

The administrator-configured BUSINESS_DB_HOST and BUSINESS_DB_PORT are the
only allowed network endpoint in this local-development increment. This
prevents user-provided arbitrary network targets. System and application
databases are blocked. Connection records are user-owned and encrypted with
Fernet, and the API never returns passwords or ciphertext. A saved
connection is checked again before schema discovery or chat execution.
Conversation history is bound to the selected connection after the first
successful answer/clarification; switching databases starts a fresh chat.
The existing default sample database remains shared among local app users.
Access to saved connections is isolated; do not expose this local setup to
untrusted users or the public internet.

Endpoints: GET/POST /api/connections, POST /api/connections/test,
POST /api/connections/{id}/test. GET /api/database/status and
GET /api/database/schema accept an optional connection_id. POST /api/chat
also accepts connection_id, with absent/null selecting the default database.

Automated tests cover ownership, encryption, tampering, unsafe target
rejection and conversation isolation using mock MySQL connections and
SQLite application storage. Verify the real MySQL connection locally.
PostgreSQL, SQLite/CSV/Excel import, editing/removing saved connections,
and arbitrary remote hosts are not implemented in this increment.

## Phase 5b — CSV and Excel dataset uploads

Pull main and restart both servers. No new dependencies, credentials, or
application database migrations are needed (openpyxl is already in
requirements.txt). Use the Databases tab, choose or drop a CSV or XLSX file,
and click Upload & connect. The file appears in the connection dropdown.

Try the synthetic `database/demo_upload.csv` included in this repository.
Open Schema Explorer (the CSV creates a table named `data`), then AI Chat:
- Sum revenue by city.
- Which product has the highest revenue?
- Show monthly revenue as a line chart.

CSV must be UTF-8, comma-separated, with a header row. Excel must be standard
.xlsx (no macros/password protection); header is the first row, each worksheet
becomes a table and formula cells use cached values, not formula execution.
Column and sheet names are normalized and duplicate names made unique.
Integer/real types are inferred from consistent numeric values; mixed values,
leading-zero identifiers and date text remain text. REAL is floating point;
financial precision-sensitive data should use an appropriately typed SQL
database. Limits: 10 MB compressed input, 60 MB workbook expansion, 10
worksheets, 20,000 data rows per table, 100 columns, 200,000 cells across the
file, 4,000 characters per cell, and 20 total saved sources per user.

Imports are persisted as separate user-owned SQLite files in
`backend/.querymind_data/` (or administrator-configured UPLOAD_DIRECTORY).
The folder is excluded from Git. Data files and result previews are not
encrypted at rest; use an encrypted disk and trusted local data. Do not
upload confidential data that you are not authorized to store/analyze.
The original file bytes are not retained; normalized imported rows are.
Native SQLite database uploads and PostgreSQL connection support are described in Phase 6a below.

SQLite uses dialect-aware SQL planning and validation, read-only immutable
file connections, a SQLite authorizer allowlist, VM execution timeouts and
row/response size caps. Metadata and historical SQL are sent to the LLM
as before, not the underlying table rows. Chat remains bound to its source.
Saved datasets are durable; dataset deletion and account storage lifecycle
management are not yet implemented. Run only as a trusted local app.

Tests exercise real SQLite ingestion and query execution, ownership,
authorization, malformed uploads and limits. Groq is mocked in automated
tests; verify live natural-language questions on your local instance.

## Phase 5c — Workspace UI, query exports and analytics

Pull main and restart the backend and Vite. No new dependencies or database
migration are required.

- The redesigned workspace includes light/dark mode, a data source selector,
  responsive chat layout, searchable conversation history, rename/delete
  actions, collapsible SQL, and result pagination (20 rows per page).
- Select CSV or Excel on a query answer to download the result rows currently
  available to that answer, including rows on other pagination pages. A
  saved conversation may contain a limited result preview; the export is
  explicitly limited to that preview. Re-run the question for fresh results.
  Exports are authenticated and generated on the local backend without
  re-executing SQL. CSV cells are escaped against spreadsheet formula
  injection; XLSX text stays text, including large identifiers and decimal
  strings. CSV/Excel are capped at 1,000 rows, 200 columns and an 8 MB
  request. Export does not fetch data beyond query limits.
- Analytics displays your successful saved query count, total returned rows
  (not unique records), average execution duration, and saved conversations.
  The activity chart and searchable SQL history use the latest 100
  successful executions, across all of your sources. Failed query metrics
  are not collected in this increment. Deleting a conversation deletes its
  stored messages and query history (therefore also changes the dashboard).
- Theme preference is saved in local storage; no access tokens or database
  credentials are saved there.

New endpoints: GET /api/analytics, POST /api/exports/csv,
POST /api/exports/xlsx, PATCH /api/conversations/{id},
DELETE /api/conversations/{id}. Exports accept columns and rows already
returned to the client. All these endpoints require authentication;
conversation and analytics ownership is checked server-side.

Run backend tests and frontend production build:
```powershell
cd backend
.\venv\Scripts\python.exe -m pytest -q
cd ..\frontend
npm.cmd run build
```


## Phase 6a — PostgreSQL and native SQLite file import

Install the updated backend requirements, then restart the backend:
```powershell
cd backend
.\venv\Scripts\python.exe -m pip install -r requirements.txt
.\venv\Scripts\python.exe start_verified_backend.py
```

Connections now offers MySQL and PostgreSQL, and accepts standalone SQLite
database files (.db, .sqlite, .sqlite3) in addition to CSV and XLSX. No
application database migration is needed. Older saved MySQL connections
remain compatible.

For an optional direct SQLite test, from the repository root run:
```powershell
.\backend\venv\Scripts\python.exe database\create_demo_sqlite.py
```
Upload database/demo_dataset.db via Connections, select it, then ask
"Show total order amount by customer city". The fictional sample totals
are Mumbai 4400 and Pune 1750. A source SQLite database must be a
standalone, consistent file in DELETE journal mode, not an active WAL
database. The importer copies ordinary table data and supported primary
and foreign key metadata into a separate bounded read-only snapshot.
Views, triggers, indexes, custom constraints and exact type declarations
are not preserved; generated/hidden columns and virtual tables are
rejected. Existing upload size, table, row and cell limits still apply.

PostgreSQL is optional. Provision a separate business database on a trusted
PostgreSQL instance. The endpoint is restricted to administrator-configured
POSTGRES_DB_HOST and POSTGRES_DB_PORT (defaults 127.0.0.1:5432). Set these
in backend/.env if needed, then restart. Use a dedicated non-admin login
role with SELECT only on the eligible business tables in public. Example
SQL for an administrator connected to a dedicated database named college
(replace the password placeholder locally, never commit the real password):

```sql
CREATE ROLE querymind_pg_reader LOGIN PASSWORD 'REPLACE_LOCALLY';
GRANT CONNECT ON DATABASE college TO querymind_pg_reader;
GRANT USAGE ON SCHEMA public TO querymind_pg_reader;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO querymind_pg_reader;
```

The role must not own the database or tables, have effective write grants
(including inherited grants), or have database/public-schema CREATE
privileges. On older or customized installations PUBLIC may have CREATE
on public; an administrator must configure a dedicated database to meet
these restrictions. Do not change privileges on a shared database without
reviewing the impact. In Connections, choose PostgreSQL, enter the database
name and reader credentials, test, save, select, and ask a question.
Only ordinary readable public tables are exposed (not views or inheritance
parents); other schemas and custom functions are outside this increment.
Queries use explicit table qualification, a pg_catalog search path,
read-only transactions, statement/lock timeouts, and bounded results.
Stored credentials are encrypted using the existing connection key.
The PostgreSQL server and its administrators must be trusted; the app
does not sandbox a hostile database server.

Automated tests cover PostgreSQL validation, mocked connection/execution and
real SQLite ingestion and queries. A live PostgreSQL integration test
requires a locally provisioned server and is not verified by the mocked tests.

## Phase 6b — Schema RAG and context retrieval

Pull main and restart the backend and frontend. No new packages, database
migration, embedding API key, or vector database is required.

For each chat request, QueryMind retrieves schema metadata from the
authenticated user's active database. Small schemas are included in full.
For larger schemas, a local lexical index ranks table/column identifiers
using inverse document frequency, business/Hinglish synonyms, exact
identifier matches, recent conversation questions and prior SQL. It then
adds foreign-key join paths (up to four edges) and relevant neighbors
within a bounded context. The selected schema is sent to Groq as untrusted
JSON metadata; no table rows are used for retrieval. There is no shared
index or cache between users or connections.

The default schema context limits are 12 tables and 24,000 UTF-8 bytes,
configurable in backend/.env with SCHEMA_RAG_MAX_TABLES (1–40) and
SCHEMA_RAG_MAX_BYTES (2,048–64,000). These bound the schema portion of
the prompt, not total model tokens. Whole table definitions are retained;
very wide tables that do not fit are omitted rather than silently
truncating columns. Unmatched questions on a large schema ask for
clarification. The full authorized schema remains the SQL validation
boundary; SQL must also reference retrieved tables when the schema is
partial. Self-correction re-runs retrieval and all validations.

Each answer includes an expandable **Schema context** section explaining
which tables were retrieved. For example, try "Show completed revenue by
product category", followed by "What about Mumbai?". With the default
four-table sample database, all four tables fit, which is expected.
For a larger schema, the retrieval count may be smaller than the total.

This is an implemented lexical/graph RAG pipeline, not a vector embedding
search. Vocabulary or unconventional identifiers can reduce recall; users
can specify exact table/column names, and the administrator can adjust
the bounded context. Full metadata discovery still occurs on every
question. No claim of vector-semantic retrieval or faster database
execution is made. Automated tests cover 49-table ranking, foreign-key
bridges, English/Hinglish, follow-ups, exact identifiers, context limits,
isolation, retries, blocked omitted tables, and actual SQLite join
execution with a mocked LLM. Live Groq testing remains local.

## Phase 6c — Business insights and AI-prioritized recommendations

Pull main and restart both servers. No new dependency, API key or migration
is required. Query answers now include a Business insights panel calculated
locally from the actual returned rows:

- Up to three confidently recognized numeric business measures (e.g. revenue,
  amount, quantity, count, profit): minimum, maximum and arithmetic mean
  of returned numeric values, excluding null and nonnumeric values.
- Highest/lowest returned category labels when the category labels are unique
  and extrema are not tied. Identifiers, contact fields, and codes are not
  treated as measures.
- First-to-last change for distinct, valid ISO calendar dates or months
  (chronologically ordered), including percentage change only for a
  strictly positive baseline. This is not a trend forecast or proof of cause.
- Scope and missing-data notices, plus suggested analysis steps. A capped
  result is explicitly identified; the average of returned aggregates is
  not an average of underlying transactions. Values can be rounded for display.

Local insights and recommendations are automatic. For optional AI-prioritized
recommendations, tick the checkbox below the chat input before submitting a
question. The checkbox resets after sending. Groq receives only fixed action
descriptions and abstract categorical signals (e.g. missing values,
variation, endpoint direction, result cap flag). No raw rows, individual
numeric values, column names, date labels, SQL or question text are sent in
this additional recommendation call. The model selects up to three
allowlisted action IDs. All factual findings remain deterministic and no
unverified AI claim is displayed. If the optional model call fails or returns
invalid IDs, local recommendations remain available. The additional call
has an eight-second client timeout and no retries.

Insights are saved alongside the owned conversation result and displayed
when it is reopened. If the stored row preview is truncated, the panel
identifies that the findings were computed before truncation; these
additional data summaries are subject to the same local data storage
privacy considerations as query results. No business findings are passed to
future SQL-planning history.

Test with "Show monthly completed sales trends" or "Show total completed
revenue by product category". Enable AI-prioritized recommendations for a
second question and check its mode label. Numeric columns with unfamiliar
names may not be summarized; use clear SQL aliases, e.g. total_revenue.
Automated tests cover exact decimal computations, missing values,
date sorting, tied extrema, result caps, anonymized model payload,
consent, invalid recommendation IDs, graceful fallback, and persistence.
Live Groq testing remains local.


### SQL driver compatibility fix

If a monthly trend question returned HTTP 503 despite both MySQL databases
being connected, the underlying PyMySQL driver could have interpreted
literal percent signs in DATE_FORMAT (or LIKE and modulo) as placeholders
when SQLAlchemy supplied an empty parameter collection. Validated
parameter-free analytical SQL now uses SQLAlchemy's no-parameter DBAPI
execution path. PostgreSQL uses the same option. This does not relax SQL
validation, database permissions, or result limits. Restart the backend
after pulling the fix. Regression tests exercise actual PyMySQL formatting
and the SQLAlchemy MySQL dialect without a live server.

## Phase 6d — Responsive workspace polish

Pull main and restart Vite; there are no new runtime dependencies, database
migrations or backend changes in this update. The refined interface adds a
responsive conversation drawer, database connection status checked against
the API, a searchable schema explorer, compact result tables with row
filtering and optional text wrapping, and collapsible SQL with copy controls.
The result filter searches the rows already returned (not the entire database);
CSV and Excel downloads retain the available unfiltered result.

Optional frontend browser smoke test (fictional API fixtures, no live database
or Groq credentials required): start Vite, then in a separate terminal run
from the repository root:

```powershell
python -m pip install playwright
python -m playwright install chromium
$env:QUERYMIND_UI_URL = "http://127.0.0.1:5173"
python frontend/tests/ui_smoke.py
```

Adjust the URL if Vite is running on a different port. Tests cover desktop
and mobile navigation, result filtering, pagination, SQL visibility, theme
switching and schema search. The fixture-based test does not replace live
end-to-end testing with your own MySQL and Groq configuration.

## Phase 7a — Docker Compose local demo

This is a **local development/demo deployment**, not an Internet-facing
production deployment. It uses a new MySQL 8.4 instance and a production-built
React frontend served by Nginx. FastAPI and MySQL have no published ports;
only the frontend is published, on `127.0.0.1:8080`. The backend resolves the
database via Docker's internal network and has outbound access for Groq.
MySQL initializes the schema, five application tables, sample business data,
and separate runtime accounts (business SELECT-only; application DML only).
No PostgreSQL server is included; CSV/Excel/SQLite import works in the same
way as the local application. Image tags are version-family tags, not pinned
digests, and Python dependencies are not yet locked.

The existing Windows MySQL service, local uploads and `backend/.env` are not
used or changed. Docker has **its own** database, accounts, chats and uploaded
datasets. Register a new QueryMind login the first time. The SQL files run only
on first initialization of an empty Docker MySQL volume.

### Windows

Install Docker Desktop from https://www.docker.com/products/docker-desktop/
and start it (use Linux containers / WSL 2). From the repository root:

```powershell
git pull origin main
docker --version
docker compose version
python scripts/setup_docker_env.py
docker compose --env-file .env.docker up -d --build --wait
docker compose --env-file .env.docker ps
```

The setup script prompts for the Groq key without echoing it and the model ID
(use the model already working on your account). Enter an empty key only if
you want to test authentication, database connectivity, and schema without AI.
It generates independent database passwords, JWT and connection-encryption
secrets. It will never overwrite an existing `.env.docker`. Do not commit,
share or screenshot that file. Do not print expanded Compose configuration
or Docker inspection output containing environment variables. Anyone with Docker
administrator access can inspect container environment secrets; protect the
host and the file. In a production environment use a secret manager.

Open **http://127.0.0.1:8080**. Register, sign in, check Schema Explorer for
four tables, then query "Show monthly completed sales trends" with a valid
Groq key.

Run live verification against the Docker database (no AI calls):

```powershell
Invoke-RestMethod http://127.0.0.1:8080/api/health
docker compose --env-file .env.docker exec backend python verify_container.py
```

Expected: application tables OK, business SELECT-only account OK with 8
customers, and monthly analytical SQL OK. A healthy endpoint is a liveness
check, not proof of Groq connectivity.

To stop the containers without deleting the data:

```powershell
docker compose --env-file .env.docker down
```

To start again (the same credentials and named volumes are reused):

```powershell
docker compose --env-file .env.docker up -d --wait
```

Keep both the database and uploaded-data volumes, and securely back up
`.env.docker` (especially the encryption key) together with data backups.
Do not use `down -v` or remove volumes unless deliberately deleting the
Docker data. Changing database passwords in an environment file does not
rotate users in an already-initialized MySQL volume. To update only a Groq
key or model, edit those values privately in `.env.docker` and recreate the
backend using `docker compose --env-file .env.docker up -d --wait backend`.

If Docker is unavailable, continue with the existing Windows development
commands instead. If startup fails, inspect `docker compose --env-file
.env.docker ps` and service logs locally, redacting secrets before sharing
them. If port 8080 is occupied, change only the host-side port in the Compose
file (e.g. `127.0.0.1:8081:8080`). If a build cannot pull an image, confirm
Docker Desktop is running and has access to its registry.

Automated non-container checks: `python -m unittest scripts.test_docker_setup`
from the root, backend `python -m pytest -q`, and frontend `npm ci` /
`npm run build`. Live container testing requires a running Docker engine.
Before public deployment, add TLS, login abuse controls, resource quotas,
dependency/image scanning and backups. The configured default business
database is a shared demo across registered users; do not put private
business data there on a multi-user public instance.

## Phase 7b — Security smoke testing

The Windows Docker demo has been verified with healthy frontend, backend
and MySQL containers, all application tables present, 8 sample customers,
SELECT-only business credentials and a three-month analytical query.
The next security increment adds basic login/registration throttling at the
Docker Nginx boundary (10 requests/minute per observed client IP with a
short burst allowance). The proxy returns HTTP 429 for excess requests.
Direct development API access does not use this proxy; do not expose
Uvicorn or the local demo publicly. Shared IP addresses can share the
rate budget. This is not a complete abuse-prevention system.

Pull and rebuild from the repository root:

```powershell
git pull origin main
git check-ignore backend/.env .env.docker
docker compose --env-file .env.docker up -d --build --wait
docker compose --env-file .env.docker exec frontend nginx -t
docker compose --env-file .env.docker exec backend python verify_security.py
```

The security verifier tests anonymous access, invalid bearer tokens, login,
cross-user conversation reads/renames/deletions/chat, unapproved database
endpoints, non-echoed credentials, actual business database read-only grants,
and destructive/cross-database SQL rejection. It creates two uniquely named
temporary accounts and a temporary conversation; it removes the accounts
in a finally block and never executes destructive SQL against the business
database. Run only against the local demo. It does not use Groq or perform
a full penetration test. If interrupted during execution, temporary
security-check accounts may remain.

Rotate any API key, database password or signing secret that has appeared
in screenshots, chat, logs or commits. Replace the Groq key in the relevant
local environment files, not in source code. Preserve database volume
passwords unless rotating them in MySQL itself. Preserve the connection
encryption key or saved connection credentials become unreadable.
