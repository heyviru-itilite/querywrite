"""Deterministic, dependency-free retrieval for compact analyst context packs."""

from __future__ import annotations

import argparse
import json
import math
import re
from collections import Counter
from pathlib import Path


AGENT_DIR = Path(__file__).resolve().parent
RAW_DIR = AGENT_DIR / "db_context" / "_raw"
KNOWLEDGE_DIR = AGENT_DIR / "knowledge"
TOKEN_RE = re.compile(r"[a-zA-Z][a-zA-Z0-9_]{1,}")
STOPWORDS = {
    "a", "all", "an", "and", "any", "as", "at", "be", "build", "by", "can",
    "csv", "data", "date", "do", "for", "from", "give", "i", "in", "is", "it",
    "me", "of", "on", "or", "output", "query", "redash", "show", "table", "that",
    "the", "this", "to", "use", "want", "with",
}


def tokens(text):
    return [t.lower() for t in TOKEN_RE.findall(text or "") if t.lower() not in STOPWORDS]


def _load_json(path, default):
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _score(query_tokens, document, boosts=()):
    doc_counts = Counter(tokens(document))
    score = sum(1.0 + math.log1p(doc_counts[token]) for token in query_tokens if token in doc_counts)
    lowered = document.lower()
    for phrase, weight in boosts:
        if phrase and phrase.lower() in lowered:
            score += weight
    return round(score, 4)


class ContextEngine:
    def __init__(self, raw_dir=RAW_DIR, knowledge_dir=KNOWLEDGE_DIR):
        self.raw_dir = Path(raw_dir)
        self.knowledge_dir = Path(knowledge_dir)
        self.metrics = _load_json(self.knowledge_dir / "metrics.json", [])
        self.joins = _load_json(self.knowledge_dir / "joins.json", [])
        self.queries = _load_json(self.raw_dir / "queries.json", {})
        self.schemas = {}
        for path in sorted(self.raw_dir.glob("ds_*_schema.json")):
            payload = _load_json(path, {})
            if payload:
                self.schemas[int(payload["id"])] = payload

    def retrieve(self, prompt, max_metrics=3, max_queries=3, max_tables=6,
                 exclude_query_ids=(), include_sql=True):
        query_tokens = tokens(prompt)
        expense_intent = any(token in {"expense", "payout", "payments"} for token in query_tokens)
        phrases = [(" ".join(query_tokens), 4.0)] if query_tokens else []

        metric_hits = []
        for metric in self.metrics:
            document = json.dumps(metric, ensure_ascii=False)
            score = _score(query_tokens, document, phrases)
            if score:
                metric_hits.append((score, metric))
        metric_hits.sort(key=lambda item: (-item[0], item[1]["id"]))
        selected_metrics = []
        excluded = {int(value) for value in exclude_query_ids}
        for score, item in metric_hits[:max_metrics]:
            metric = dict(item, retrieval_score=score)
            metric["baseline_query_ids"] = [
                query_id for query_id in metric.get("baseline_query_ids", [])
                if int(query_id) not in excluded
            ]
            selected_metrics.append(metric)

        query_hits = []
        for raw_id, query in self.queries.items():
            query_id = int(raw_id)
            if query_id in excluded or query.get("archived"):
                continue
            document = " ".join([
                query.get("name", ""), query.get("description", ""),
                " ".join(query.get("tables", [])), query.get("sql", ""),
            ])
            score = _score(query_tokens, document, phrases)
            if score:
                query_hits.append((score, query_id, query))
        query_hits.sort(key=lambda item: (-item[0], item[1]))
        selected_queries = []
        for score, query_id, query in query_hits[:max_queries]:
            entry = {
                "id": query_id,
                "name": query.get("name"),
                "datasource_id": query.get("ds"),
                "tables": query.get("tables", []),
                "params": query.get("params", []),
                "retrieval_score": score,
            }
            if include_sql:
                entry["sql"] = query.get("sql", "")
            selected_queries.append(entry)

        primary_metric_tables = set(selected_metrics[0].get("tables", [])) if selected_metrics else set()
        secondary_metric_tables = set()
        query_tables = set()
        desired_datasources = set()
        for metric in selected_metrics[1:]:
            secondary_metric_tables.update(metric.get("tables", []))
            if metric.get("datasource_id"):
                desired_datasources.add(int(metric["datasource_id"]))
        for query in selected_queries:
            query_tables.update(query.get("tables", []))
            if query.get("datasource_id"):
                desired_datasources.add(int(query["datasource_id"]))

        table_hits = []
        primary_datasource = (int(selected_metrics[0]["datasource_id"])
                              if selected_metrics and selected_metrics[0].get("datasource_id") else None)
        for ds_id, schema_payload in self.schemas.items():
            if primary_datasource is not None and ds_id != primary_datasource and not expense_intent:
                continue
            for table in schema_payload.get("schema", []):
                table_name = table["table"]
                columns = table.get("columns", [])
                document = f"{table_name} {' '.join(columns)}"
                score = _score(query_tokens, document)
                if expense_intent and table_name == "ach_payouts":
                    score += 100
                elif expense_intent and table_name in {"ach_company", "payout_config", "payout_upload_record", "payout_upload_transaction"}:
                    score += 40
                cancellation_intent = ("cancelled" in query_tokens or "canceled" in query_tokens) and "trips" in query_tokens
                if cancellation_intent and table_name == "trip":
                    score += 100
                elif cancellation_intent and table_name in {"client", "staff"}:
                    score += 90
                if table_name in primary_metric_tables:
                    score += 60
                elif any(table_name.endswith(name.split(".")[-1]) for name in primary_metric_tables):
                    score += 50
                elif table_name in secondary_metric_tables:
                    score += 25
                elif any(table_name.endswith(name.split(".")[-1]) for name in secondary_metric_tables):
                    score += 20
                elif table_name in query_tables:
                    score += 15
                elif any(table_name.endswith(name.split(".")[-1]) for name in query_tables):
                    score += 10
                if score:
                    table_hits.append((score, ds_id, table_name, columns))
        table_hits.sort(key=lambda item: (-item[0], item[1], item[2]))
        selected_tables = [{
            "datasource_id": ds_id,
            "table": name,
            "columns": columns,
            "retrieval_score": score,
        } for score, ds_id, name, columns in table_hits[:max_tables]]

        selected_names = {item["table"] for item in selected_tables}
        selected_joins = [join for join in self.joins if
                          join["left_table"] in selected_names or
                          join["right_table"] in selected_names]

        return {
            "prompt": prompt,
            "retrieval": {
                "tokens": query_tokens,
                "limits": {"metrics": max_metrics, "queries": max_queries, "tables": max_tables},
                "excluded_query_ids": sorted(excluded),
            },
            "metrics": selected_metrics,
            "tables": selected_tables,
            "joins": selected_joins,
            "golden_queries": selected_queries,
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prompt", required=True)
    parser.add_argument("--output")
    parser.add_argument("--exclude-query", action="append", type=int, default=[])
    parser.add_argument("--no-sql", action="store_true")
    args = parser.parse_args()
    pack = ContextEngine().retrieve(
        args.prompt,
        exclude_query_ids=args.exclude_query,
        include_sql=not args.no_sql,
    )
    rendered = json.dumps(pack, indent=2, ensure_ascii=False)
    if args.output:
        path = Path(args.output)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(rendered + "\n", encoding="utf-8")
    else:
        print(rendered)


if __name__ == "__main__":
    main()
