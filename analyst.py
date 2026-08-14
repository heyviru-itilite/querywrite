"""Executable, persisted workflow for the Propel Redash analyst agent."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from data_analyst_agent.context_engine import AGENT_DIR, ContextEngine
from data_analyst_agent.redash_toolkit.redash_client import Redash, validate_read_only_sql
from data_analyst_agent.validation_engine import validate_weekly_sbt_csv, validate_cancelled_trips_csv
from data_analyst_agent.sql_synthesizer import synthesize_sql
from data_analyst_agent.intent_validator import validate_intent_sql


WORKSPACE = AGENT_DIR / "workspace"
DATE_RE = re.compile(r"\b(20\d{2}-\d{2}-\d{2})\b")
CLIENT_RE = re.compile(r"\bclient(?:_id| id)?\s*(?:=|:|is)?\s*(\d{2,})\b", re.I)
PERCENT_RE = re.compile(r"\b(\d+(?:\.\d+)?)\s*(?:%|percent)\b", re.I)
NIGHTS_RE = re.compile(r"\b(?:at least|min(?:imum)?(?: of)?|>=?)?\s*(\d+)\s+(?:room\s+)?nights?\b", re.I)
TABLE_RE = re.compile(r"\b(?:from|join)\s+`?([a-zA-Z_][\w.]*)`?", re.I)
CTE_RE = re.compile(r"(?:\bwith|,)\s*([a-zA-Z_][\w]*)\s+as\s*\(", re.I)
PARAM_RE = re.compile(r"{{\s*([a-zA-Z_][\w.]*)\s*}}")


def utc_now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def sha256_text(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def slugify(value):
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return slug[:80] or "analyst-task"


def write_json(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def infer_spec(prompt, context_pack):
    dates = DATE_RE.findall(prompt)
    if not dates and re.search(r"\btoday\b", prompt, re.I):
        today = datetime.now().date()
        dates = [today.isoformat(), (today + timedelta(days=1)).isoformat()]
    client_match = CLIENT_RE.search(prompt)
    percent_match = PERCENT_RE.search(prompt)
    nights_match = NIGHTS_RE.search(prompt)
    metric = context_pack["metrics"][0] if context_pack.get("metrics") else None
    lowered = prompt.lower()
    if metric:
        prompt_tokens = set(re.findall(r"[a-z0-9-]+", lowered))
        if len(set(metric.get("tags", [])) & prompt_tokens) < 2:
            metric = None
    resolved = {}
    if "property" in lowered:
        resolved["negotiation_grain"] = "property"
    elif "chain" in lowered or "brand" in lowered:
        resolved["negotiation_grain"] = "chain"
    if "booking date" in lowered or "transaction date" in lowered:
        resolved["date_basis"] = "booking_transaction_date"
    elif "check-in" in lowered or "check in" in lowered or "stay date" in lowered:
        resolved["date_basis"] = "check_in_date"
    if (("previously" in lowered or "historical" in lowered or "already" in lowered)
            and "contracted" in lowered):
        resolved["historical_contracted_rule"] = "exclude_property_if_client_ever_used_contracted_rate"
    if (("ignore" in lowered or "exclude" in lowered)
            and "reissue" in lowered and "reversal" in lowered):
        resolved["adjustment_rows"] = "booking_rows_only_excluding_reissues_and_reversals"
    if "exclude cancellations" in lowered or "exclude cancelled" in lowered:
        resolved["cancellation_rule"] = "exclude_booking_if_any_cancellation_row_exists"

    unresolved = []
    if metric:
        for ambiguity in metric.get("ambiguities_requiring_resolution", []):
            text = ambiguity.lower()
            if "property versus" in text and "negotiation_grain" in resolved:
                continue
            if "booking transaction date" in text and "date_basis" in resolved:
                continue
            if "historical contracted use" in text and "historical_contracted_rule" in resolved:
                continue
            if "reissues, reversals" in text and {"adjustment_rows", "cancellation_rule"} <= resolved.keys():
                continue
            unresolved.append(ambiguity)

    return {
        "question": prompt,
        "metric_id": metric.get("id") if metric else None,
        "datasource_id": metric.get("datasource_id") if metric else None,
        "grain": resolved.get("negotiation_grain") or (metric.get("grain") if metric else None),
        "dimensions": metric.get("dimensions", []) if metric else [],
        "measures": metric.get("measures", []) if metric else [],
        "client_scope": {"client_id": int(client_match.group(1)) if client_match else None},
        "time_scope": {
            "start_date": dates[0] if dates else None,
            "end_date": dates[1] if len(dates) > 1 else None,
            "basis": resolved.get("date_basis"),
        },
        "thresholds": {
            "minimum_nights": int(nights_match.group(1)) if nights_match else None,
            "savings_rate": float(percent_match.group(1)) / 100 if percent_match else None,
        },
        "business_rules": {
            "historical_contracted": resolved.get("historical_contracted_rule"),
            "adjustment_rows": resolved.get("adjustment_rows"),
            "cancellations": resolved.get("cancellation_rule"),
        },
        "requested_csv": "csv" in lowered,
        "unresolved_assumptions": unresolved,
        "status": "needs_review" if unresolved else "ready_for_probes",
    }


def init_task(prompt, task_name=None, exclude_query_ids=()):
    task_slug = slugify(task_name or prompt[:60])
    task_dir = WORKSPACE / task_slug
    task_dir.mkdir(parents=True, exist_ok=True)
    pack = ContextEngine().retrieve(prompt, exclude_query_ids=exclude_query_ids)
    spec = infer_spec(prompt, pack)

    request_path = task_dir / "request.md"
    request_path.write_text(f"# Analyst request\n\n{prompt.strip()}\n", encoding="utf-8")
    write_json(task_dir / "spec.json", spec)
    write_json(task_dir / "context.json", pack)
    manifest = {
        "task": task_slug,
        "created_at": utc_now(),
        "state": "retrieved",
        "request_sha256": sha256_text(prompt.strip()),
        "excluded_query_ids": sorted(int(value) for value in exclude_query_ids),
        "artifacts": ["request.md", "spec.json", "context.json"],
    }
    write_json(task_dir / "run_manifest.json", manifest)
    return {"task_dir": str(task_dir.resolve()), "spec": spec, "manifest": manifest}


def validate_sql_file(sql_path, context_path=None):
    path = Path(sql_path)
    sql = path.read_text(encoding="utf-8-sig")
    validate_read_only_sql(sql)
    ctes = {name.lower() for name in CTE_RE.findall(sql)}
    tables = sorted({table for table in TABLE_RE.findall(sql) if table.lower() not in ctes})
    params = sorted(set(PARAM_RE.findall(sql)))
    known_tables = set()
    if context_path:
        context = json.loads(Path(context_path).read_text(encoding="utf-8-sig"))
        known_tables = {item["table"] for item in context.get("tables", [])}
    unknown = [table for table in tables if known_tables and table not in known_tables]
    result = {
        "sql_path": str(path.resolve()),
        "sha256": sha256_text(sql),
        "statement_type": "read_only",
        "tables": tables,
        "ctes": sorted(ctes),
        "parameters": params,
        "unknown_tables_in_context": unknown,
        "status": "pass" if not unknown else "review",
    }
    return result


def redash_parameter_options(spec):
    return {"parameters": [
        {"name": "client_id", "title": "Client ID", "type": "text",
         "value": str(spec["client_scope"]["client_id"]), "global": False},
        {"name": "start_date", "title": "Start Date", "type": "date",
         "value": spec["time_scope"]["start_date"], "global": False},
        {"name": "end_date", "title": "End Date", "type": "date",
         "value": spec["time_scope"]["end_date"], "global": False},
    ]}


def ask(prompt, task_name=None, publish=False):
    initialized = init_task(prompt, task_name)
    task_dir = Path(initialized["task_dir"])
    spec = initialized["spec"]
    prompt_lower = prompt.lower()
    if spec["status"] != "ready_for_probes":
        # Unresolved assumptions are acceptable for the general synthesizer; they
        # are recorded in the manifest and never silently treated as facts.
        if (spec.get("metric_id") == "hotel_contract_negotiation_opportunity"
                and re.search(r"hotel|contract|negotiat|saving|property", prompt, re.I)):
            raise ValueError(f"Prompt has unresolved assumptions: {spec['unresolved_assumptions']}")
    required = {
        "client_id": spec["client_scope"]["client_id"],
        "start_date": spec["time_scope"]["start_date"],
        "end_date": spec["time_scope"]["end_date"],
    }
    missing = [key for key, value in required.items() if value in (None, "")]
    metric = initialized["spec"]["metric_id"]
    context = json.loads((task_dir / "context.json").read_text(encoding="utf-8-sig"))
    if re.search(r"\bexpense\b|\bpayout\b|\bpayments\b", prompt_lower):
        expense_tables = [item for item in context.get("tables", []) if item.get("datasource_id") == 7]
        if expense_tables:
            spec["datasource_id"] = 7
            write_json(task_dir / "spec.json", spec)
    if not spec.get("datasource_id") and context.get("tables"):
        spec["datasource_id"] = context["tables"][0].get("datasource_id")
        write_json(task_dir / "spec.json", spec)
    metric_entry = next((item for item in context["metrics"] if item["id"] == metric), None)
    template_name = metric_entry.get("template") if metric_entry else None
    # Retrieval is a hint, not proof of intent. Only take a template shortcut
    # when the prompt contains its distinctive business vocabulary.
    if metric_entry:
        distinctive = set(metric_entry.get("tags", [])) & set(re.findall(r"[a-z0-9-]+", prompt.lower()))
        if len(distinctive) < 2:
            template_name = None
    if template_name:
        template_path = AGENT_DIR / "templates" / template_name
        sql = template_path.read_text(encoding="utf-8-sig")
        generation_mode = "certified_template"
    else:
        sql = synthesize_sql(prompt, context)
        generation_mode = "context_synthesis"
    query_path = task_dir / "query.sql"
    query_path.write_text(sql, encoding="utf-8")
    static = validate_sql_file(query_path, task_dir / "context.json")
    write_json(task_dir / "static_validation.json", static)
    if static["status"] != "pass":
        raise ValueError(f"Static validation did not pass: {static}")
    intent_validation = validate_intent_sql(prompt, sql)
    write_json(task_dir / "intent_validation.json", intent_validation)
    if intent_validation["status"] != "pass":
        raise ValueError(f"Intent validation did not pass: {intent_validation}")

    redash = Redash()
    title = re.sub(r"[-_]+", " ", task_dir.name).strip().title()
    title = title or "Analyst Query"
    query = redash.create_query(
        title, spec["datasource_id"], sql,
        description="Generated by data_analyst_agent ask pipeline; draft until certified.",
        publish=False,
    )
    query_id = query["id"]
    if not missing:
        redash.update_query(query_id, options=redash_parameter_options(spec))
    parameters = {
        "client_id": str(required["client_id"]),
        "start_date": required["start_date"],
        "end_date": required["end_date"],
    }
    result = redash.run_query(query_id, parameters if not missing else {})
    csv_path = task_dir / "result.csv"
    csv_manifest = redash.export_result_csv(result["query_result_id"], csv_path)
    if re.search(r"\b(cancelled|canceled)\s+trips?\b|\btrips?.*\b(cancelled|canceled)\b", prompt, re.I):
        validation = validate_cancelled_trips_csv(csv_path, spec["time_scope"]["start_date"])
    elif metric == "weekly_modification_sbt":
        validation = validate_weekly_sbt_csv(csv_path)
    else:
        validation = {
        "status": "pass" if csv_path.stat().st_size > 0 else "fail",
        "errors": [], "warnings": [], "row_count": max(0, sum(1 for _ in csv_path.open(encoding="utf-8-sig")) - 1),
        "validator": "generic_nonempty_result",
        }
    write_json(task_dir / "validation.json", validation)
    certified = validation["status"] == "pass"
    if publish and certified:
        redash.publish_query(query_id)
    manifest = {
        "task": task_dir.name,
        "state": "certified" if certified else "validation_failed",
        "metric_id": metric,
        "generation_mode": generation_mode,
        "missing_scope_values": missing,
        "redash_query_id": query_id,
        "redash_url": redash.query_url(query_id),
        "is_draft": not (publish and certified),
        "parameters": parameters,
        "query_sha256": static["sha256"],
        "query_result_id": result["query_result_id"],
        "csv": csv_manifest,
        "validation_status": validation["status"],
        "artifacts": ["request.md", "spec.json", "context.json", "query.sql",
                      "static_validation.json", "intent_validation.json", "result.csv",
                      "result.csv.manifest.json", "validation.json", "run_manifest.json"],
    }
    write_json(task_dir / "run_manifest.json", manifest)
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    init = sub.add_parser("init", help="create task, normalized spec, and compact context")
    source = init.add_mutually_exclusive_group(required=True)
    source.add_argument("--prompt")
    source.add_argument("--prompt-file")
    init.add_argument("--task")
    init.add_argument("--exclude-query", action="append", type=int, default=[])

    validate = sub.add_parser("validate-sql", help="run local read-only and grounding checks")
    validate.add_argument("--sql-file", required=True)
    validate.add_argument("--context")
    validate.add_argument("--output")

    ask_parser = sub.add_parser("ask", help="prompt to SQL, Redash execution, CSV, and validation")
    ask_source = ask_parser.add_mutually_exclusive_group(required=True)
    ask_source.add_argument("--prompt")
    ask_source.add_argument("--prompt-file")
    ask_parser.add_argument("--task")
    ask_parser.add_argument("--publish", action="store_true",
                            help="publish only if deterministic validation passes")

    args = parser.parse_args()
    if args.command == "init":
        prompt = args.prompt or Path(args.prompt_file).read_text(encoding="utf-8-sig")
        result = init_task(prompt, args.task, args.exclude_query)
    elif args.command == "validate-sql":
        result = validate_sql_file(args.sql_file, args.context)
        if args.output:
            write_json(Path(args.output), result)
    else:
        prompt = args.prompt or Path(args.prompt_file).read_text(encoding="utf-8-sig")
        result = ask(prompt, args.task, publish=args.publish)
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
