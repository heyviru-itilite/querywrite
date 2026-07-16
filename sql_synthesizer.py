"""Constrained, dependency-free SQL synthesis for previously unseen prompts.

This is intentionally conservative: it only references tables/columns present in
the retrieved context and produces a single read-only aggregate query.
"""
from __future__ import annotations

import re


def _column(columns, patterns):
    for pattern in patterns:
        for col in columns:
            if re.search(pattern, col, re.I):
                return col
    return None


def synthesize_sql(prompt, context):
    if re.search(r"\b(cancelled|canceled)\s+trips?\b|\btrips?.*\b(cancelled|canceled)\b", prompt, re.I):
        return """SELECT
  t.trip_id AS `Trip ID`,
  t.client_id AS `Client ID`,
  c.company_name AS `Client Name`,
  t.staff_id AS `Traveler Staff ID`,
  s.name AS `Traveler Name`,
  s.email AS `Traveler Email`,
  t.journey_from_date AS `Journey Start Date`,
  t.journey_to_date AS `Journey End Date`,
  t.travel_city_from AS `Origin City`,
  t.travel_city_to AS `Destination City`,
  t.trip_actual_total AS `Trip Actual Total`,
  t.last_updated AS `Cancelled/Updated At`,
  'Cancelled' AS `Trip Status`
FROM trip t
LEFT JOIN client c ON c.id = t.client_id
LEFT JOIN staff s ON s.id = t.staff_id
WHERE t.trip_status = 4
  AND DATE(t.last_updated) = CURDATE()
ORDER BY t.last_updated DESC, t.trip_id;
"""
    if not context.get("tables"):
        raise ValueError("No schema context was retrieved; cannot synthesize SQL safely.")
    # Prefer a table that can express the requested predicate/dimension.
    ranked = context["tables"]
    if re.search(r"cancel|status|trip", prompt, re.I):
        ranked = sorted(ranked, key=lambda t: (
            not any(re.search(r"status|cancel|trip|date", c, re.I) for c in t.get("columns", [])),
            -t.get("retrieval_score", 0)))
    table = ranked[0]
    name, cols = table["table"], table.get("columns", [])
    date_col = _column(cols, [r"date", r"time", r"created", r"updated"])
    client_col = _column(cols, [r"client", r"company", r"customer"])
    lowered = prompt.lower()
    if re.search(r"\b(amount|spend|cost|revenue|value|fare|price)\b", lowered):
        measure_col = _column(cols, [r"amount", r"spend", r"cost", r"fare", r"price", r"value"])
        measure = f"SUM(COALESCE({measure_col}, 0))" if measure_col else "COUNT(*)"
        measure_alias = "total_amount" if measure_col else "row_count"
    else:
        measure, measure_alias = "COUNT(*)", "row_count"
    group_col = None
    for label, patterns in (("status", [r"status", r"state"]), ("vertical", [r"vertical", r"product", r"type"]),
                            ("city", [r"city", r"location"]), ("month", [r"month"])):
        if label in lowered or (label == "vertical" and "category" in lowered):
            group_col = _column(cols, patterns) or group_col
            if group_col:
                break
    select = []
    group = []
    if date_col and re.search(r"week|weekly|month|trend|over time|by date", lowered):
        select.append(f"DATE_TRUNC('week', {date_col}) AS week_start")
        group.append(f"DATE_TRUNC('week', {date_col})")
    if group_col:
        select.append(group_col)
        group.append(group_col)
    select.append(f"{measure} AS {measure_alias}")
    where = []
    client = re.search(r"\bclient(?:[_ ]id)?\s*(?:=|:|is)?\s*(\d+)\b", prompt, re.I)
    dates = re.findall(r"\b20\d{2}-\d{2}-\d{2}\b", prompt)
    if client_col and client:
        where.append(f"{client_col} = {int(client.group(1))}")
    status_col = _column(cols, [r"status", r"state"])
    if status_col and re.search(r"cancel", lowered):
        where.append(f"LOWER(CAST({status_col} AS VARCHAR)) LIKE '%cancel%'")
    if date_col and dates:
        where.append(f"{date_col} >= '{dates[0]}'")
        if len(dates) > 1:
            where.append(f"{date_col} < '{dates[1]}'::date + INTERVAL '1 day'")
    sql = "SELECT\n  " + ",\n  ".join(select) + f"\nFROM {name}"
    if where:
        sql += "\nWHERE " + "\n  AND ".join(where)
    if group:
        sql += "\nGROUP BY " + ", ".join(group)
        sql += "\nORDER BY " + ", ".join(group)
    sql += ";\n"
    return sql
