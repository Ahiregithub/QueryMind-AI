# QueryMind AI

**An AI-powered conversational database assistant for exploring data with natural language.**

QueryMind AI turns English and Hinglish business questions into validated, read-only SQL, executes them against the selected data source, and presents results as tables, charts, and business insights. Follow-up questions use conversation context, so users can explore data without writing SQL manually.

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-backend-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-Vite-149ECA?logo=react&logoColor=white)
![MySQL](https://img.shields.io/badge/MySQL-8.4-4479A1?logo=mysql&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)

**Status:** working local Docker demo · 118 backend tests passed · live MySQL and security smoke checks passed. No paid hosting or public deployment is required.

[Features](#features) · [Architecture](#architecture) · [Run locally](#run-locally-with-docker) · [Demo workflow](#demo-workflow) · [Security](#security-and-limitations)

## Product preview

![QueryMind AI chat workspace](docs/screenshots/workspace.jpg)

![Monthly revenue query and SQL results](docs/screenshots/query-results.jpg)

![Monthly revenue chart and business insights](docs/screenshots/analytics-chart.jpg)

*Screenshots are captured from the actual React UI with controlled test fixtures based on the fictional sales dataset. They illustrate the interface, not live AI execution or production performance.*

## Features

| Capability | Implementation |
|---|---|
| Natural-language analytics | English/Hinglish normalization, aggregation/date/chart hints, Groq LLM planning with structured JSON |
| Schema awareness | Automatic discovery of tables, column types, primary and foreign keys |
| Schema retrieval (RAG) | Local lexical ranking and foreign-key graph expansion for large schemas; bounded context, no embedding service |
| Text-to-SQL | Schema-aware SELECT, joins, aggregates, CTEs and subqueries; SQLGlot AST validation |
| Conversational intelligence | Context-aware follow-ups, user-owned chat history, structured query plans and bounded SQL self-correction |
| Multiple data sources | MySQL, optional PostgreSQL, uploaded CSV/XLSX/SQLite files converted to bounded SQLite snapshots |
| Results and visualization | Searchable paginated tables, SQL copy, Recharts bar/line/pie charts, CSV/XLSX export |
| Business insights | Deterministic summaries of returned measures and temporal changes; optional AI prioritization of safe recommendation signals |
| Query analytics | Saved successful queries, returned rows, execution duration, activity and searchable history |
| Security | JWT authentication, Argon2 password hashing, encrypted saved connection credentials, access checks, read-only grants and time/row limits |
| Deployment | Docker Compose, Nginx reverse proxy, persistent local database and upload volumes |

## Architecture

```mermaid
flowchart TD
    U[User: English or Hinglish] --> FE[React + Recharts]
    FE --> N[Nginx reverse proxy]
    N --> API[FastAPI]
    API --> AUTH[Authentication and ownership]
    AUTH --> MEM[(Application MySQL database)]
    AUTH --> NLP[NLP question and recent context]
    NLP --> RET[Schema discovery and lexical RAG]
    RET --> DS[(Selected business data source)]
    RET --> LLM[Groq: structured SQL plan]
    LLM --> VAL[SQLGlot validation and limits]
    VAL --> EXEC[Read-only SQL executor]
    EXEC --> DS
    EXEC -->|Recognized SQL error: at most 2 retries| LLM
    EXEC --> OUT[Result processing and insights]
    OUT --> MEM
    OUT --> FE
```

The application database stores users, conversations, messages, query history and connection metadata. The business database is separate and uses a different, SELECT-only account. Uploaded datasets are copied into per-user SQLite snapshots.

### Technology stack

- **Frontend:** React, Vite, JavaScript, HTML/CSS, Recharts
- **Backend:** Python, FastAPI, Pydantic, SQLAlchemy, PyMySQL, psycopg
- **AI:** Groq API, structured prompting, configurable supported model ID (current default: `openai/gpt-oss-120b`; not a Llama-only implementation)
- **Data:** MySQL, PostgreSQL business connections, SQLite snapshots, OpenPyXL
- **Validation and security:** SQLGlot, Argon2, JWT, Fernet
- **Delivery:** Docker Compose, Nginx, GitHub, pytest, Playwright

## Run locally with Docker

Prerequisites: Git, Python 3.12 or compatible Python 3, Docker Desktop with a running Linux container engine, and a Groq API key with available quota for AI chat. There is no paid service requirement for the local demo.

```powershell
git clone https://github.com/Ahiregithub/QueryMind-AI.git
cd QueryMind-AI
python scripts/setup_docker_env.py
docker compose --env-file .env.docker up -d --build --wait
```

The setup script securely prompts for the API key and model ID, generates distinct database passwords and encryption/signing secrets, and creates a local `.env.docker` file. It does not overwrite an existing file. Skip the key only if testing without AI.

Open **http://127.0.0.1:8080** and create an account. Docker initializes a separate sample database containing 8 customers, products, orders and order items.

```powershell
docker compose --env-file .env.docker ps
docker compose --env-file .env.docker exec backend python verify_container.py
docker compose --env-file .env.docker exec backend python verify_security.py
```

To stop without deleting data:

```powershell
docker compose --env-file .env.docker down
```

To restart after a laptop reboot, start Docker Desktop then run:

```powershell
docker compose --env-file .env.docker up -d --wait
```

Do not remove volumes or regenerate the environment file if you want to preserve existing Docker accounts, chat history and uploaded datasets.

For development without Docker, environment configuration, data source setup and troubleshooting, see [Local setup](docs/LOCAL_SETUP.md).

## Demo workflow

1. Register or sign in and open **Schema Explorer**. Inspect `customers`, `products`, `orders` and `order_items`.
2. Open AI Chat and ask:

   - Show top 5 customers by completed revenue.
   - What about customers from Mumbai?
   - Show their monthly purchase trends.
   - Mumbai se kitne customers hain?

   The fictional default dataset contains 3 Mumbai customers and 8 customers overall. Exact model-generated SQL may vary; review the query and result.

3. Expand SQL, inspect results and charts, filter returned rows, export to CSV or Excel.
4. Open Databases and upload [demo_upload.csv](database/demo_upload.csv). Select the new dataset, start a new chat and ask: **Show total revenue by city.**
5. Open Analytics and review saved query execution history.

See [Demo and verification guide](docs/DEMO.md) for expected sample values, a recording plan and test commands.

## Project structure

```text
QueryMind-AI/
├── backend/
│   ├── app/
│   │   ├── core/          Authentication and authorization
│   │   ├── database/      SQLAlchemy engines and sessions
│   │   ├── llm/           Groq query planning and insights
│   │   ├── models/        Application database entities
│   │   ├── nlp/           Question preprocessing
│   │   ├── routers/       FastAPI endpoints
│   │   ├── schemas/       Pydantic request/response models
│   │   ├── services/      Schema retrieval, conversations, data imports
│   │   └── sql/           SQL validation and execution
│   ├── tests/             Automated backend regression tests
│   └── Dockerfile
├── frontend/
│   ├── src/               React workspace and charts
│   ├── tests/             Browser smoke tests
│   └── Dockerfile
├── database/              Schema, sample data and example CSV
├── docker/                MySQL initialization and read-only accounts
├── scripts/               Docker environment setup
├── docs/                  Documentation and UI screenshots
└── docker-compose.yml
```

## API overview

| Method | Path | Function |
|---|---|---|
| GET | `/api/health` | API liveness |
| POST | `/api/auth/register`, `/api/auth/login` | Account and token |
| GET | `/api/database/status`, `/api/database/schema` | Connection and metadata |
| POST | `/api/chat` | Natural-language SQL and results |
| GET/POST | `/api/conversations` | List or create chats |
| GET/PATCH/DELETE | `/api/conversations/{id}` | Read, rename or delete owned chat |
| GET/POST | `/api/connections` | List or save sources |
| POST | `/api/connections/test`, `/api/connections/upload` | Test source or import dataset |
| GET | `/api/analytics` | User-owned query history metrics |
| POST | `/api/exports/{format}` | Download CSV or XLSX |

The protected API endpoints require a bearer token. Swagger is available on the directly running development backend at `http://127.0.0.1:8000/docs`.

## Testing and security

| Check | Verification |
|---|---|
| Backend automated tests | 118 passed |
| Docker environment setup tests | 4 passed |
| Frontend production build | Passed |
| Desktop and mobile UI tests | Passed against mocked API fixtures |
| Live Docker services | Frontend, backend and MySQL reported healthy on Windows |
| Live MySQL verification | Application tables, 8 customers, SELECT-only grants, 3 months of analytical results |
| Live security smoke | Anonymous/invalid tokens rejected, user ownership, invalid DB target, SQL rejection and cleanup passed |
| Nginx configuration | Syntax check passed |

These are local and fixture-based results, not third-party certification or a production penetration test.

### Security and limitations

- Credentials must remain local in ignored environment files. Never commit or screenshot secrets.
- The default sample database is shared by local registered users; saved connections and conversations are user-owned.
- Generated SQL is treated as untrusted, validated and executed with read-only permissions. This reduces risk but does not guarantee model accuracy.
- Groq receives question/context/schema metadata, not raw query result rows for planning. Optional AI recommendations receive only abstract derived signals. Ask only questions and use schema metadata authorized for external processing.
- Results are capped at 500 rows by default, and old conversation answers may store a bounded preview. Charts show up to 30 returned rows.
- PostgreSQL support has automated tests but has not been demonstrated against a live PostgreSQL server here.
- Local Docker exposes only the Nginx frontend on loopback. It is **not an Internet-facing production deployment**. Public exposure would require additional TLS, abuse controls, quotas, secrets management, dependency/image scanning, backups and privacy review.
- Groq model availability and free quotas can change. No public hosting or unlimited AI access is promised.

[Development history](docs/DEVELOPMENT_HISTORY.md) preserves the original phase-by-phase implementation notes for reference.

---

Built by **Nandini Ahire** — AI, data analytics and data engineering portfolio project.
