"""Result-grounded descriptive analytics; no untrusted rows sent to an LLM."""
from datetime import date
from decimal import Decimal, InvalidOperation, localcontext
import re

from app.schemas.chat import BusinessInsights, InsightFinding

# Numeric identifiers, dates, codes and personal data are not measures.
METRIC = re.compile(r"\b(total|sum|count|avg|average|sales?|revenue|amount|quantity|qty|price|profit|cost|units?|expense|income|margin|rate|percent(age)?|duration|metric|score|balance|discount|tax|shipping|payment|stock|inventory|weight|volume|value|population|temperature|salary|wage|distance)\b")
EXCLUDE = re.compile(r"\b(id|identifier|code|zip|postal|phone|mobile|ssn|account|card|number|year|month|day|date|rank|key|pin|age|email)\b")
DIMENSION = re.compile(r"\b(category|city|region|segment|department|country|state|store|brand|product|channel)\b")
PERIOD = re.compile(r"\b(month|date|period|day|week|year|quarter|time)\b")
MAX_METRICS = 3


def words(name):
    return re.sub(r"[^a-z0-9]+", " ", re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", name).lower()).strip()


def decimal_number(value):
    if isinstance(value, bool) or not isinstance(value, (str, int, float, Decimal)):
        return None
    text = str(value)
    if len(text) > 80 or not re.fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]{1,3})?", text.strip()):
        return None
    try:
        number = Decimal(text.strip())
        if not number.is_finite() or abs(number) > Decimal("1e40") or (number and number.adjusted() < -30):
            return None
        return number
    except InvalidOperation:
        return None


def display(number):
    if not number:
        return "0"
    # Avoid lost currency precision, enormous strings or scientific-notation
    # rounding mistaken for exact values. 6 significant fractional places.
    with localcontext() as ctx:
        ctx.prec = 100
        if abs(number) < Decimal("0.000001"):
            return f"{number:.3E}"
        value = format(number.quantize(Decimal("0.000001")), "f").rstrip("0").rstrip(".")
    return value if value not in {"", "-0"} else "0"


def period(value):
    if not isinstance(value, str):
        return None
    try:
        if re.fullmatch(r"\d{4}-\d{2}", value):
            return date.fromisoformat(value + "-01"), "month"
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            return date.fromisoformat(value), "date"
    except ValueError:
        pass
    return None


def short(value):
    return str(value).replace("\n", " ").replace("\r", " ")[:90]


ACTIONS = {
    "check_coverage": "Check the SQL filters and result limit; run a wider aggregate if you need a complete picture.",
    "check_missing": "Investigate missing or nonnumeric values before drawing conclusions from this measure.",
    "compare_segments": "Compare higher and lower returned values by a relevant category, location or product, and check whether volumes differ.",
    "investigate_change": "Compare the first and last periods against other periods and business factors; the observed change does not establish a cause.",
    "monitor_stability": "Compare additional time periods to confirm whether the observed endpoint stability continues.",
    "check_definition": "Verify the measure definition and aggregation level before using it for a business decision.",
    "add_breakdown": "Ask for a breakdown by category or time period to understand what contributes to the returned value.",
}


def analyze_result(result):
    rows = result["rows"]
    columns = result["columns"]
    total = len(rows)
    scope = f"Based on {total} returned row(s), not necessarily the complete business dataset."
    if result.get("limit_reached"):
        scope += " The result limit was reached."
    scope += " Numeric summaries may be rounded; averages describe returned values, not underlying transaction averages."
    candidates = []
    signals = []
    findings = []

    def offer(action):
        if action not in candidates:
            candidates.append(action)

    if result.get("limit_reached"):
        offer("check_coverage")
    if not total:
        return BusinessInsights(scope="No returned rows; there is no data to analyze.",
                                findings=[], recommendations=[], recommendation_mode="not_applicable"), [], []

    # A period column is usable only with valid, distinct ISO dates/months in
    # a consistent granularity. Sort rather than trusting row ordering.
    timeline = None
    for index, column in enumerate(columns):
        if not PERIOD.search(words(column)):
            continue
        parsed = [period(row[index]) if len(row) > index else None for row in rows]
        if all(parsed) and len({p[1] for p in parsed}) == 1 and len({p[0] for p in parsed}) == total:
            timeline = sorted(range(total), key=lambda i: parsed[i][0])
            period_index = index
            break

    # Only label extrema when each returned row has a unique category
    # label. This does not group rows or claim a category-wide total.
    dimension = None
    for index, column in enumerate(columns):
        if not DIMENSION.search(words(column)) or EXCLUDE.search(words(column)):
            continue
        labels = [row[index] if len(row) > index else None for row in rows]
        if all(isinstance(v, str) and 0 < len(v.strip()) <= 90 for v in labels) and len(set(labels)) == total:
            dimension = labels
            break

    measures = 0
    for index, column in enumerate(columns):
        name = words(column)
        if EXCLUDE.search(name) or not METRIC.search(name):
            continue
        values = [decimal_number(row[index]) if len(row) > index else None for row in rows]
        valid = [v for v in values if v is not None]
        if not valid:
            continue
        measures += 1
        label = short(column)
        low, high = min(valid), max(valid)
        with localcontext() as ctx:
            ctx.prec = 100
            mean = sum(valid, Decimal(0)) / len(valid)
        if len(valid) == 1:
            detail = f"Returned numeric value: {display(valid[0])}."
            offer("add_breakdown")
        else:
            detail = f"Minimum {display(low)} · Maximum {display(high)} · Average {display(mean)}."
            if low != high:
                offer("compare_segments")
                if dimension is not None:
                    max_indices = [i for i, v in enumerate(values) if v == high]
                    min_indices = [i for i, v in enumerate(values) if v == low]
                    if len(max_indices) == 1:
                        detail += f" Highest returned label: {short(dimension[max_indices[0]])}."
                    if len(min_indices) == 1:
                        detail += f" Lowest returned label: {short(dimension[min_indices[0]])}."
        if len(valid) < total:
            detail += f" {total - len(valid)} missing or nonnumeric value(s) excluded."
            offer("check_missing")
        findings.append(InsightFinding(kind="measure", title=label, detail=detail))
        signal = {"kind": "measure", "multiple_values": len(valid) > 1,
                  "missing_values": len(valid) < total, "variation": low != high}
        if timeline is not None and total >= 2 and len(valid) == total:
            first, last = timeline[0], timeline[-1]
            before, after = values[first], values[last]
            with localcontext() as ctx:
                ctx.prec = 100
                difference = after - before
                percentage = difference / before * 100 if before > 0 else None
            direction = "increased" if difference > 0 else "decreased" if difference < 0 else "was unchanged"
            detail = (f"From {short(rows[first][period_index])} ({display(before)}) to "
                      f"{short(rows[last][period_index])} ({display(after)}): {direction}"
                      f" by {display(abs(difference))} in absolute units.")
            if percentage is not None:
                detail += f" Relative change: {display(percentage)}%."
            detail += " Endpoint comparison only; intervening periods may differ."
            findings.append(InsightFinding(kind="trend", title=f"{label} over time", detail=detail))
            signal["endpoint_direction"] = direction
            offer("investigate_change" if difference else "monitor_stability")
        signals.append(signal)
        if measures == MAX_METRICS:
            break
    if not findings:
        findings.append(InsightFinding(kind="coverage", title="Returned records",
                                       detail=f"{total} row(s) with {len(columns)} column(s). No confidently recognized numeric business measure was summarized."))
        offer("add_breakdown")
    offer("check_definition")
    insights = BusinessInsights(scope=scope, findings=findings,
                                recommendations=[ACTIONS[key] for key in candidates[:3]],
                                recommendation_mode="local")
    # No question, SQL, column name, result values, dates, or row labels.
    return insights, candidates, signals
