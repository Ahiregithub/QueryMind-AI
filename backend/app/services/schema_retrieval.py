"""Local, lexical schema RAG: rank metadata and retain foreign-key join paths.

No business rows, remote embedding API, or shared index/cache. The index is
built for the already authorized database on each request.
"""
from collections import Counter, deque
from dataclasses import dataclass
import json
import math
import re

import sqlglot
from sqlglot import exp
from sqlglot.errors import SqlglotError
from sqlglot.optimizer.scope import traverse_scope

STOP = set("a an the is are of for in on to by and or from show me all list get give what which how many about please data records table tables ka ki ke ko se mein me hai hain bata dikhao dikha karo kitne kitni mujhe unke unka unki aur".split())
SYNONYMS = {
    "grahak": {"customer", "client"}, "customers": {"customer"},
    "bikri": {"sale", "revenue", "amount"}, "sale": {"revenue", "amount"},
    "kamai": {"revenue", "income", "amount"}, "kharcha": {"expense", "cost"},
    "shehar": {"city"}, "shahar": {"city"}, "mahin": {"month", "date"},
    "mahine": {"month", "date"}, "monthly": {"month", "date"},
    "purchase": {"order", "sale"}, "purchases": {"order", "sale"},
    "kharid": {"order", "purchase"}, "product": {"item"},
    "employee": {"staff"}, "salary": {"pay", "wage"}, "revenue": {"amount", "sale", "income"},
    "customer": {"client"}, "client": {"customer"},
}


def tokens(text):
    text = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", str(text))
    words = re.findall(r"[^\W_]+", text.casefold(), flags=re.UNICODE)
    result = set()
    for word in words:
        if word in STOP or word.isdigit() or len(word) < 2:
            continue
        if len(word) > 4 and word.endswith("ies"):
            word = word[:-3] + "y"
        elif len(word) > 3 and word.endswith("s") and not word.endswith(("ss", "us", "is")):
            word = word[:-1]
        result.add(word)
    return result


def expanded(text):
    raw = tokens(text)
    return raw | {term for word in raw for term in SYNONYMS.get(word, ())}


def sql_tables(sql, schema):
    """Only actual source table names from recent validated SQL are useful."""
    try:
        dialect = {"postgresql": "postgres"}.get(schema.get("dialect"), schema.get("dialect", "mysql"))
        tree = sqlglot.parse_one(sql[:12000], read=dialect)
        return {source.name for scope in traverse_scope(tree)
                for _, source in scope.selected_sources.values()
                if isinstance(source, exp.Table)}
    except (SqlglotError, ValueError):
        return set()


@dataclass(frozen=True)
class Retrieval:
    schema: dict
    total_tables: int
    selected_tables: tuple[str, ...]
    partial: bool
    bytes_used: int


def json_size(value):
    return len(json.dumps(value, ensure_ascii=False).encode("utf-8"))


def retrieve_schema(schema, question, history=(), correction=None, *, max_tables=12, max_bytes=24000):
    tables = {t["name"]: t for t in schema.get("tables", [])}
    count = len(tables)
    # Include relationships only between actual tables in the selected source.
    edges = [r for r in schema.get("relationships", [])
             if r.get("from_table") in tables and r.get("target_table") in tables]
    graph = {name: set() for name in tables}
    for edge in edges:
        a, b = edge["from_table"], edge["target_table"]
        graph[a].add(b)
        graph[b].add(a)

    def project(names):
        selected = set(names)
        documents = []
        for name in names:
            table = tables[name]
            # Do not include omitted table names or descriptions through FK metadata.
            document = {k: table[k] for k in ("name", "columns", "primary_key") if k in table}
            document["foreign_keys"] = [fk for fk in table.get("foreign_keys", [])
                                        if fk.get("target_table") in selected]
            documents.append(document)
        return {"dialect": schema.get("dialect", "mysql"), "database": schema.get("database"),
                "table_count": len(names), "total_table_count": count,
                "partial_schema": len(names) < count, "tables": documents,
                "relationships": [r for r in edges if r["from_table"] in selected and r["target_table"] in selected]}

    def result(names):
        context = project(names)
        return Retrieval(context, count, tuple(names), len(names) < count, json_size(context))

    if count <= max_tables:
        complete = result(list(tables))
        if complete.bytes_used <= max_bytes:
            return complete

    current = tokens(question)
    terms = expanded(question)
    names_tokens = {name: tokens(name) for name in tables}
    column_tokens = {name: set().union(*(tokens(col["name"]) for col in table.get("columns", [])))
                     for name, table in tables.items()}
    frequency = Counter(term for name in tables for term in names_tokens[name] | column_tokens[name])
    idf = {term: 1 + math.log((count + 1) / (freq + 1)) for term, freq in frequency.items()}

    def score(name, query, exact):
        return sum(idf.get(term, 0) * (1 if term in exact else .55) *
                   (4 if term in names_tokens[name] else 1)
                   for term in query & (names_tokens[name] | column_tokens[name]))

    # Exact identifier matches win over shared words (e.g. archive_20 vs
    # archive_21). Escape identifiers; metadata is untrusted.
    folded = question.casefold()
    current_scores = {name: score(name, terms, current) +
                      (20 if re.search(r"(?<!\w)" + re.escape(name.casefold()) + r"(?!\w)", folded) else 0)
                      for name in tables}
    prior_scores = Counter()
    prior_tables = set()
    for age, item in enumerate(reversed(list(history)[-8:])):
        weight = .65 / (1 + age)
        if item.get("role") == "assistant":
            referenced = sql_tables(item.get("sql") or "", schema) & tables.keys()
            if not prior_tables and referenced:
                prior_tables = referenced
            for name in referenced:
                prior_scores[name] += 8 * weight
        elif item.get("role") == "user":
            historical = expanded(item.get("question", ""))
            for name in tables:
                prior_scores[name] += weight * score(name, historical, historical)
    # Corrections can reselect real source tables but never bypass validation.
    if correction:
        for name in sql_tables(correction.get("previous_sql", ""), schema) & tables.keys():
            prior_scores[name] += 12

    followup = bool(re.search(r"\b(what about|and|their|those|them|same|these|previous|unke|unka|unki|inme|uska|aur)\b", question.casefold()))
    history_weight = 1.0 if followup or not any(current_scores.values()) else .25
    scores = {name: current_scores[name] + history_weight * prior_scores[name] for name in tables}
    ranked = sorted((name for name in tables if scores[name] > 0), key=lambda name: (-scores[name], name))
    # With no retrieval evidence, ask for a more specific question rather than
    # select unrelated tables alphabetically.
    if not ranked:
        return result([])

    selected = []
    def add(group):
        candidate = list(dict.fromkeys([*selected, *group]))
        if len(candidate) > max_tables or json_size(project(candidate)) > max_bytes:
            return False
        selected[:] = candidate
        return True

    def path_to_selected(name):
        if not selected:
            return [name]
        queue = deque([(name, [name])])
        seen = {name}
        while queue:
            node, path = queue.popleft()
            if node in selected:
                return list(reversed(path))
            # Bound exploration; meaningful joins should be short.
            if len(path) >= 5:
                continue
            for target in sorted(graph[node]):
                if target not in seen:
                    seen.add(target)
                    queue.append((target, [*path, target]))
        return [name]

    # Prioritize an explicit current match and preserve recent SQL references for
    # contextual follow-ups, then ranked hits plus shortest join paths.
    seeds = ranked[:min(6, max_tables)]
    if followup:
        seeds = list(dict.fromkeys([*seeds[:1], *sorted(prior_tables, key=lambda n: (-scores[n], n)), *seeds]))
    for name in seeds:
        if name not in selected:
            add(path_to_selected(name))

    # One-hop FK neighbors can supply fact/dimension context. Do not fill the
    # whole table budget with unrelated zero-score tables.
    neighbors = {neighbor for name in selected for neighbor in graph[name]} - set(selected)
    for name in sorted(neighbors, key=lambda n: (-scores[n], n)):
        add([name])
    return result(selected)
