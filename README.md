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
