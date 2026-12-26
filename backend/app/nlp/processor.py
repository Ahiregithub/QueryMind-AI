import re
from dataclasses import dataclass


@dataclass(frozen=True)
class QuestionContext:
    question: str
    aggregation_hint: str | None
    chart_hint: str | None
    dates: tuple[str, ...]


def process_question(text: str) -> QuestionContext:
    question = " ".join(text.strip().split())
    lowered = question.casefold()
    chart = None
    if any(word in lowered for word in ("trend", "monthly", "mahin", "line chart")):
        chart = "line"
    elif any(word in lowered for word in ("pie chart", "share by", "proportion")):
        chart = "pie"
    elif any(word in lowered for word in ("bar chart", "compare", "chart", "graph", "top ")):
        chart = "bar"
    aggregation = next((hint for hint, words in {
        "sum": ("revenue", "total sales", "total amount", "kul bikri"),
        "count": ("how many", "count", "kitne", "kitni"),
        "average": ("average", "avg", "ausat"),
    }.items() if any(word in lowered for word in words)), None)
    return QuestionContext(question, aggregation, chart, tuple(re.findall(r"\b\d{4}-\d{2}-\d{2}\b", question))[:20])
