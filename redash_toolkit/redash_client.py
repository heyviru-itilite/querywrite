"""
Redash API client + CLI — the standing toolkit for the Data Analyst Agent.

Credentials come from .redash_config / query_config.py conventions (hardcoded
here to match the rest of the repo — same tech-debt caveat).

Library usage:
    from data_analyst_agent.redash_toolkit.redash_client import Redash
    r = Redash()
    r.schema(4, filter="lc_financial")     # tables + columns for a data source
    r.run_adhoc(4, "SELECT 1")             # ad-hoc SQL -> rows
    r.run_query(5138, {"client_id": 1388, ...})  # saved query w/ params -> rows
    q = r.create_query("Propel[US] - X", 4, sql, description="...")
    r.update_query(q["id"], sql=new_sql)

CLI usage (run from repo root):
    python data_analyst_agent/redash_toolkit/redash_client.py datasources
    python data_analyst_agent/redash_toolkit/redash_client.py schema 4 --filter financial
    python data_analyst_agent/redash_toolkit/redash_client.py query-get 5138
    python data_analyst_agent/redash_toolkit/redash_client.py catalog --search "Propel"
    python data_analyst_agent/redash_toolkit/redash_client.py run-adhoc 4 --sql "SELECT NOW()"
    python data_analyst_agent/redash_toolkit/redash_client.py run-adhoc 4 --sql-file q.sql --max-rows 20
    python data_analyst_agent/redash_toolkit/redash_client.py run-query 5138 --param client_id=1388 \
        --param "date_range.start=2026-04-01" --param "date_range.end=2026-06-30"
    python data_analyst_agent/redash_toolkit/redash_client.py query-create --name "Propel[US] - X" \
        --ds 4 --sql-file q.sql --description "..."
    python data_analyst_agent/redash_toolkit/redash_client.py query-update 5600 --sql-file q.sql
"""

import argparse
import csv
import hashlib
import io
import json
import os
import re
import time
from pathlib import Path

import requests

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_REDASH_URL = "https://analytics1.itilite.net"


def _load_config(path=None):
    """Load simple KEY=VALUE config without adding a dotenv dependency."""
    config = {}
    config_path = Path(path or os.environ.get("REDASH_CONFIG_FILE", REPO_ROOT / ".redash_config"))
    if config_path.exists():
        for raw_line in config_path.read_text(encoding="utf-8-sig").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            config[key.strip()] = value.strip().strip('"').strip("'")
    return config


def redash_settings(config_path=None):
    file_config = _load_config(config_path)
    url = os.environ.get("REDASH_URL") or file_config.get("REDASH_URL") or DEFAULT_REDASH_URL
    api_key = os.environ.get("REDASH_API_KEY") or file_config.get("REDASH_API_KEY")
    if not api_key:
        raise RedashError(
            "REDASH_API_KEY is missing. Set it in the environment or .redash_config."
        )
    return url, api_key


_BLOCKED_SQL = re.compile(
    r"\b(?:insert|update|delete|replace|merge|alter|drop|truncate|create|grant|revoke|"
    r"call|execute|prepare|deallocate|load|outfile|dumpfile|lock|unlock)\b",
    re.IGNORECASE,
)


def validate_read_only_sql(sql):
    """Fail closed for ad-hoc SQL. Allows SELECT/WITH and a single trailing semicolon."""
    if not isinstance(sql, str) or not sql.strip():
        raise RedashError("SQL must be a non-empty string")
    scrubbed = re.sub(r"/\*.*?\*/", " ", sql, flags=re.DOTALL)
    scrubbed = re.sub(r"--[^\r\n]*", " ", scrubbed).strip()
    statements = [part.strip() for part in scrubbed.split(";") if part.strip()]
    if len(statements) != 1:
        raise RedashError("Only one read-only SQL statement is allowed")
    statement = statements[0]
    if not re.match(r"^(?:select|with|explain\s+select|explain\s+with)\b", statement, re.I):
        raise RedashError("Only SELECT, WITH, or EXPLAIN SELECT statements are allowed")
    if _BLOCKED_SQL.search(statement):
        raise RedashError("Potentially mutating or privileged SQL is not allowed")
    return sql

# Job statuses from Redash
_PENDING, _STARTED, _SUCCESS, _FAILURE, _CANCELLED = 1, 2, 3, 4, 5


class RedashError(RuntimeError):
    pass


class Redash:
    def __init__(self, url=None, api_key=None, config_path=None):
        if url is None or api_key is None:
            configured_url, configured_key = redash_settings(config_path)
            url = url or configured_url
            api_key = api_key or configured_key
        self.url = url.rstrip("/")
        self.s = requests.Session()
        self.s.headers["Authorization"] = f"Key {api_key}"

    # ---------- low level ----------
    def _get(self, path, **kw):
        # analytics1 intermittently drops idle/long connections; retry transient errors
        last = None
        for attempt in range(4):
            try:
                r = self.s.get(f"{self.url}{path}", timeout=60, **kw)
                r.raise_for_status()
                return r.json()
            except (requests.ConnectionError, requests.Timeout) as e:
                last = e
                time.sleep(2 * (attempt + 1))
        raise RedashError(f"GET {path} failed after retries: {last}")

    def _post(self, path, payload=None, timeout=60):
        r = self.s.post(f"{self.url}{path}", json=payload, timeout=timeout)
        r.raise_for_status()
        return r.json()

    # ---------- metadata ----------
    def datasources(self):
        return self._get("/api/data_sources")

    def schema(self, ds_id, filter=None):
        """Tables + columns for a data source. Normalizes column entries to strings."""
        raw = self._get(f"/api/data_sources/{ds_id}/schema").get("schema", [])
        out = []
        for t in raw:
            cols = [c["name"] if isinstance(c, dict) else c for c in t.get("columns", [])]
            if filter and filter.lower() not in t["name"].lower():
                continue
            out.append({"table": t["name"], "columns": cols})
        return out

    def get_query(self, query_id):
        return self._get(f"/api/queries/{query_id}")

    def catalog(self, search=None, page_size=100, max_pages=20):
        """All saved queries (id, name, data_source_id, is_archived, ...)."""
        results, page = [], 1
        while page <= max_pages:
            params = {"page": page, "page_size": page_size}
            if search:
                params["q"] = search
            batch = self._get("/api/queries", params=params)
            results.extend(batch["results"])
            if page * page_size >= batch["count"]:
                break
            page += 1
        return results

    # ---------- execution ----------
    def _poll_job(self, job, timeout_s=600):
        deadline = time.time() + timeout_s
        while time.time() < deadline:
            status = job["status"]
            if status == _SUCCESS:
                return job["query_result_id"]
            if status in (_FAILURE, _CANCELLED):
                raise RedashError(f"Query failed: {job.get('error') or job}")
            time.sleep(2)
            job = self._get(f"/api/jobs/{job['id']}")["job"]
        raise RedashError(f"Timed out after {timeout_s}s waiting for query")

    def _result_rows(self, query_result_id):
        data = self._get(f"/api/query_results/{query_result_id}.json")
        qr = data["query_result"]["data"]
        return {
            "query_result_id": query_result_id,
            "columns": [c["name"] for c in qr["columns"]],
            "column_metadata": qr["columns"],
            "rows": qr["rows"],
        }

    def run_adhoc(self, ds_id, sql, timeout_s=600):
        """Execute raw SQL against a data source. Returns {columns, rows}."""
        validate_read_only_sql(sql)
        resp = self._post("/api/query_results", {
            "query": sql, "data_source_id": int(ds_id),
            "max_age": 0, "parameters": {},
        }, timeout=120)
        if "job" in resp:
            rid = self._poll_job(resp["job"], timeout_s)
        else:  # cached result returned inline
            rid = resp["query_result"]["id"]
        return self._result_rows(rid)

    def run_query(self, query_id, parameters=None, timeout_s=600):
        """Execute a saved query (applies its default params merged with overrides)."""
        payload = {"max_age": 0, "parameters": parameters or {}}
        resp = self._post(f"/api/queries/{query_id}/results", payload, timeout=120)
        if "job" in resp:
            rid = self._poll_job(resp["job"], timeout_s)
        else:
            rid = resp["query_result"]["id"]
        return self._result_rows(rid)

    # ---------- authoring ----------
    def create_query(self, name, ds_id, sql, description="", options=None, publish=False):
        validate_read_only_sql(sql)
        q = self._post("/api/queries", {
            "name": name, "data_source_id": int(ds_id), "query": sql,
            "description": description, "options": options or {"parameters": []},
        })
        if publish:
            q = self.publish_query(q["id"])
        return q

    def update_query(self, query_id, sql=None, name=None, description=None, options=None):
        payload = {}
        if sql is not None:
            validate_read_only_sql(sql)
            payload["query"] = sql
        if name is not None:
            payload["name"] = name
        if description is not None:
            payload["description"] = description
        if options is not None:
            payload["options"] = options
        return self._post(f"/api/queries/{query_id}", payload)

    def publish_query(self, query_id):
        return self._post(f"/api/queries/{query_id}", {"is_draft": False})

    def archive_query(self, query_id):
        return self._post(f"/api/queries/{query_id}", {"is_archived": True})

    def export_result_csv(self, query_result_id, output_path):
        """Export the exact immutable result id used for validation as UTF-8 CSV."""
        result = self._result_rows(query_result_id)
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=result["columns"], extrasaction="ignore")
            writer.writeheader()
            writer.writerows(result["rows"])
        sha256 = hashlib.sha256(path.read_bytes()).hexdigest()
        manifest = {
            "path": str(path.resolve()),
            "query_result_id": query_result_id,
            "row_count": len(result["rows"]),
            "columns": result["columns"],
            "sha256": sha256,
        }
        manifest_path = path.with_suffix(path.suffix + ".manifest.json")
        manifest["manifest_path"] = str(manifest_path.resolve())
        manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        return manifest

    def query_url(self, query_id):
        return f"{self.url}/queries/{query_id}"


# ---------------- CLI ----------------

def _parse_params(pairs):
    """['client_id=1388', 'date_range.start=2026-01-01'] -> nested param dict."""
    params = {}
    for p in pairs or []:
        k, _, v = p.partition("=")
        if "." in k:  # date-range style: name.start / name.end
            base, sub = k.split(".", 1)
            params.setdefault(base, {})[sub] = v
        else:
            params[k] = v
    return params


def _print(obj, max_rows=None):
    if isinstance(obj, dict) and "rows" in obj and max_rows is not None:
        obj = {"query_result_id": obj.get("query_result_id"),
               "columns": obj["columns"], "row_count": len(obj["rows"]),
               "rows": obj["rows"][:max_rows],
               "csv_export": obj.get("csv_export")}
    print(json.dumps(obj, indent=2, default=str))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("datasources")

    p = sub.add_parser("schema")
    p.add_argument("ds_id", type=int)
    p.add_argument("--filter", help="substring match on table name")
    p.add_argument("--tables-only", action="store_true")

    p = sub.add_parser("query-get")
    p.add_argument("query_id", type=int)
    p.add_argument("--sql-only", action="store_true")

    p = sub.add_parser("catalog")
    p.add_argument("--search")

    for name in ("run-adhoc",):
        p = sub.add_parser(name)
        p.add_argument("ds_id", type=int)
        p.add_argument("--sql")
        p.add_argument("--sql-file")
        p.add_argument("--max-rows", type=int, default=50)
        p.add_argument("--timeout", type=int, default=600)
        p.add_argument("--csv-output", help="export the exact executed result id to CSV")

    p = sub.add_parser("run-query")
    p.add_argument("query_id", type=int)
    p.add_argument("--param", action="append", help="key=value (dotted for ranges)")
    p.add_argument("--max-rows", type=int, default=50)
    p.add_argument("--timeout", type=int, default=600)
    p.add_argument("--csv-output", help="export the exact executed result id to CSV")

    p = sub.add_parser("query-create")
    p.add_argument("--name", required=True)
    p.add_argument("--ds", type=int, required=True)
    p.add_argument("--sql-file", required=True)
    p.add_argument("--description", default="")
    p.add_argument("--publish", action="store_true",
                   help="publish immediately; default is safe draft creation")

    p = sub.add_parser("query-update")
    p.add_argument("query_id", type=int)
    p.add_argument("--sql-file")
    p.add_argument("--name")
    p.add_argument("--description")
    p.add_argument("--options-file", help="JSON file containing the full Redash options object")

    p = sub.add_parser("query-publish")
    p.add_argument("query_id", type=int)

    p = sub.add_parser("query-archive")
    p.add_argument("query_id", type=int)

    p = sub.add_parser("result-export")
    p.add_argument("query_result_id", type=int)
    p.add_argument("--output", required=True)

    a = ap.parse_args()
    r = Redash()

    if a.cmd == "datasources":
        _print([{"id": d["id"], "name": d["name"], "type": d["type"]} for d in r.datasources()])
    elif a.cmd == "schema":
        s = r.schema(a.ds_id, filter=a.filter)
        _print([t["table"] for t in s] if a.tables_only else s)
    elif a.cmd == "query-get":
        q = r.get_query(a.query_id)
        if a.sql_only:
            print(q["query"])
        else:
                _print({k: q.get(k) for k in
                    ("id", "name", "description", "data_source_id", "is_archived",
                     "is_draft", "updated_at", "latest_query_data_id", "options", "query")})
    elif a.cmd == "catalog":
        qs = r.catalog(search=a.search)
        _print([{"id": q["id"], "name": q["name"], "ds": q["data_source_id"],
                 "archived": q["is_archived"], "updated": q["updated_at"]} for q in qs])
    elif a.cmd == "run-adhoc":
        sql = a.sql or open(a.sql_file, encoding="utf-8").read()
        result = r.run_adhoc(a.ds_id, sql, timeout_s=a.timeout)
        if a.csv_output:
            result["csv_export"] = r.export_result_csv(result["query_result_id"], a.csv_output)
        _print(result, max_rows=a.max_rows)
    elif a.cmd == "run-query":
        result = r.run_query(a.query_id, _parse_params(a.param), timeout_s=a.timeout)
        if a.csv_output:
            result["csv_export"] = r.export_result_csv(result["query_result_id"], a.csv_output)
        _print(result, max_rows=a.max_rows)
    elif a.cmd == "query-create":
        sql = open(a.sql_file, encoding="utf-8").read()
        q = r.create_query(a.name, a.ds, sql, a.description, publish=a.publish)
        _print({"id": q["id"], "name": q["name"], "url": r.query_url(q["id"])})
    elif a.cmd == "query-update":
        sql = open(a.sql_file, encoding="utf-8").read() if a.sql_file else None
        options = json.loads(open(a.options_file, encoding="utf-8").read()) if a.options_file else None
        q = r.update_query(a.query_id, sql=sql, name=a.name,
                           description=a.description, options=options)
        _print({"id": q["id"], "name": q["name"], "url": r.query_url(q["id"])})
    elif a.cmd == "query-publish":
        q = r.publish_query(a.query_id)
        _print({"id": q["id"], "name": q["name"], "is_draft": q.get("is_draft"),
                "url": r.query_url(q["id"])})
    elif a.cmd == "query-archive":
        q = r.archive_query(a.query_id)
        _print({"id": q["id"], "name": q["name"], "is_archived": q.get("is_archived")})
    elif a.cmd == "result-export":
        _print(r.export_result_csv(a.query_result_id, a.output))


if __name__ == "__main__":
    main()
