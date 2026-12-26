from typing import Literal
from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=3000)
    conversation_id: int | None = Field(default=None, gt=0)
    connection_id: int | None = Field(default=None, gt=0)
    ai_recommendations: bool = False


class QueryPlan(BaseModel):
    intent: Literal["query", "clarify"]
    sql: str | None = Field(default=None, max_length=12000)
    explanation: str = Field(min_length=1, max_length=2000)
    chart: Literal["none", "bar", "line", "pie"] = "none"


class SchemaRetrievalInfo(BaseModel):
    total_tables: int
    selected_tables: list[str] = Field(default_factory=list)
    partial: bool
    context_bytes: int


class InsightFinding(BaseModel):
    kind: Literal["measure", "trend", "coverage"]
    title: str = Field(max_length=120)
    detail: str = Field(max_length=1200)


class BusinessInsights(BaseModel):
    scope: str
    findings: list[InsightFinding] = Field(default_factory=list, max_length=6)
    recommendations: list[str] = Field(default_factory=list, max_length=3)
    recommendation_mode: Literal["local", "ai", "fallback", "not_applicable"] = "local"


class ChatResponse(BaseModel):
    intent: Literal["query", "clarify"]
    dialect: Literal["mysql", "sqlite", "postgresql"] = "mysql"
    explanation: str
    sql: str | None = None
    columns: list[str] = Field(default_factory=list)
    rows: list[list] = Field(default_factory=list)
    row_count: int = 0
    duration_ms: int = 0
    limit_reached: bool = False
    chart: Literal["none", "bar", "line", "pie"] = "none"

    connection_id: int | None = None
    conversation_id: int | None = None
    correction_attempts: int = 0
    result_summary: str = ""
    history_preview: bool = False
    schema_retrieval: SchemaRetrievalInfo | None = None
    business_insights: BusinessInsights | None = None
