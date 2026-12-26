from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.routers import auth, chat, database, conversations, connections, analytics, exports

app = FastAPI(title="QueryMind AI", version="0.6.0")
app.include_router(auth.router)
app.include_router(database.router)
app.include_router(chat.router)
app.include_router(conversations.router)
app.include_router(connections.router)
app.include_router(analytics.router)
app.include_router(exports.router)


@app.exception_handler(RequestValidationError)
async def safe_validation_errors(request: Request, exc: RequestValidationError):
    # Do not echo input values (possibly credentials) in error responses.
    return JSONResponse(status_code=422, content={"detail": [{"loc": list(e["loc"]), "msg": e["msg"], "type": e["type"]} for e in exc.errors()]})


@app.get("/")
def root():
    return {"application": "QueryMind AI", "message": "Backend is running successfully"}


@app.get("/api/health")
def health():
    return {"status": "healthy", "service": "querymind-backend"}
