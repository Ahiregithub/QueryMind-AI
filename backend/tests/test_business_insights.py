from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from app.services.business_insights import analyze_result, decimal_number, display
from app.llm import insight_client
from app.config import get_settings
from app.routers import chat
from app.nlp.processor import process_question
from app.schemas.chat import QueryPlan
from app.services.conversations import stored_response


def result(cols, rows, capped=False):
    return {"sql": "SELECT * FROM orders", "columns": cols, "rows": rows,
            "row_count": len(rows), "duration_ms": 5, "limit_reached": capped}


def test_exact_decimal_and_sorted_endpoint():
    data = result(["month", "revenue"], [["2025-03", "200.30"], ["2025-01", "100.15"], ["2025-02", "150.15"]])
    insight, candidates, signals = analyze_result(data)
    assert "Minimum 100.15" in insight.findings[0].detail
    assert "Maximum 200.3" in insight.findings[0].detail
    assert "2025-01" in insight.findings[1].detail and "Relative change: 100%" in insight.findings[1].detail
    assert "investigate_change" in candidates
    assert signals[0]["endpoint_direction"] == "increased"
    assert "100.15" not in str(signals) and "2025" not in str(signals)
    assert display(decimal_number("1000")) == "1000"


def test_zero_baseline_no_pct():
    insight, _, _ = analyze_result(result(["date", "amount"], [["2025-01-01",0],["2025-01-02",10]]))
    assert "Relative change" not in insight.findings[1].detail
    assert "increased by 10" in insight.findings[1].detail


def test_missing_and_limit_scope():
    insight, candidates, signals = analyze_result(result(["amount"], [[10], [None], ["bad"], [30]], True))
    assert "Average 20" in insight.findings[0].detail
    assert "2 missing" in insight.findings[0].detail
    assert "result limit" in insight.scope
    assert "check_missing" in candidates and "check_coverage" in candidates
    assert signals[0]["missing_values"]


def test_identifiers_not_metrics_and_no_rows():
    insight, _, signals = analyze_result(result(["customer_id","phone_number","year","postal_code"], [[1,10000,2025,400001]]))
    assert insight.findings[0].kind == "coverage" and not signals
    empty, _, _ = analyze_result(result(["revenue"], []))
    assert empty.recommendation_mode == "not_applicable" and empty.findings == []


@pytest.mark.parametrize("value", [True, "NaN", float("inf"), "1e999", "123abc", "1,500", "1e-999"])
def test_reject_invalid_values(value):
    assert decimal_number(value) is None


def test_duplicate_dates_do_not_create_trend():
    insight, _, _ = analyze_result(result(["month","sales"], [["2025-01",1],["2025-01",2]]))
    assert len(insight.findings) == 1


@pytest.fixture
def mock_groq(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "unit-test-key-only")
    get_settings.cache_clear()
    client = MagicMock()
    call = client.return_value.__enter__.return_value.chat.completions.create
    monkeypatch.setattr(insight_client, "Groq", client)
    yield call
    get_settings.cache_clear()


def test_groq_prioritization_anonymous_and_constrained(mock_groq):
    data = result(["month","secret_revenue"], [["2025-01",123456],["2025-02",765432]])
    _, candidates, signals = analyze_result(data)
    mock_groq.return_value = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content='{"ids":["investigate_change"]}'))])
    assert insight_client.prioritize(candidates, signals, limit_reached=False) == ["investigate_change"]
    payload = str(mock_groq.call_args.kwargs["messages"])
    for secret in ("123456", "765432", "secret_revenue", "2025-01", "SELECT"):
        assert secret not in payload
    mock_groq.return_value.choices[0].message.content = '{"ids":["invented_action"]}'
    assert insight_client.prioritize(candidates, signals, limit_reached=False) is None
    mock_groq.return_value.choices[0].message.content = '{"ids":["investigate_change","investigate_change"]}'
    assert insight_client.prioritize(candidates, signals, limit_reached=False) is None


def test_chat_opt_in_and_fallback(monkeypatch):
    schema = {"database":"sales", "tables":[{"name":"orders"}]}
    data = result(["month","amount"], [["2025-01",1],["2025-02",2]])
    monkeypatch.setattr(chat, "generate_plan", lambda *a, **k: QueryPlan(intent="query", sql=data["sql"], explanation="Results"))
    monkeypatch.setattr(chat, "execute_query", lambda *a: data)
    calls = []
    def prioritize(candidates, signals, **opts):
        calls.append((candidates, signals))
        return ["investigate_change"]
    monkeypatch.setattr(chat, "prioritize", prioritize)
    question = process_question("Show sales trend")
    local = chat.execute_turn(question, schema, object(), [], 1, None)
    assert local.business_insights.recommendation_mode == "local" and not calls
    ai = chat.execute_turn(question, schema, object(), [], 1, None, ai_recommendations=True)
    assert ai.business_insights.recommendation_mode == "ai" and len(calls) == 1
    assert ai.business_insights.findings == local.business_insights.findings
    assert "business_insights" in stored_response(ai)
    monkeypatch.setattr(chat, "prioritize", lambda *a, **k: None)
    fallback = chat.execute_turn(question, schema, object(), [], 1, None, ai_recommendations=True)
    assert fallback.business_insights.recommendation_mode == "fallback"
    assert fallback.rows == data["rows"]


def test_category_labels_local_only():
    insight, _, signals = analyze_result(result(["city","sales"], [["Mumbai",100],["Pune",20],["Nashik",40]]))
    assert "Highest returned label: Mumbai" in insight.findings[0].detail
    assert "Lowest returned label: Pune" in insight.findings[0].detail
    assert "Mumbai" not in str(signals)
    tied, _, _ = analyze_result(result(["city","sales"], [["Mumbai",100],["Pune",100],["Nashik",40]]))
    assert "Highest returned label" not in tied.findings[0].detail
