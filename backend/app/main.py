from fastapi import FastAPI

app = FastAPI(title="QueryMind AI", version="0.1.0")


@app.get("/")
def root():
    return {"application": "QueryMind AI", "message": "Backend is running successfully"}


@app.get("/api/health")
def health():
    return {"status": "healthy", "service": "querymind-backend"}
