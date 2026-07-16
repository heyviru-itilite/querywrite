"""
Refresh the raw material behind db_context/*.md:
  - db_context/_raw/ds_<id>_schema.json   — live table/column dump per data source
  - db_context/_raw/queries.json          — id, name, ds, params, SQL for every
                                            catalogued Propel/verified query
Run whenever schemas drift or new verified queries are added, then update the
MD files by hand (they carry curated knowledge, not just dumps).

    python data_analyst_agent/redash_toolkit/refresh_context.py
"""

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from redash_client import Redash

AGENT_DIR = Path(__file__).parent.parent          # data_analyst_agent/
REPO_ROOT = AGENT_DIR.parent                      # Propel repo root
RAW = AGENT_DIR / "db_context" / "_raw"

# Data sources the analyst work actually touches
KEY_DATASOURCES = {
    3: "Travel-Slave-DB",
    4: "Travel-Slave-DB-2",
    7: "Expense-Slave-DB",
    30: "User-API-Prod",
    44: "Cards Database",
}


def known_query_ids():
    ids = set()
    sys.path.insert(0, str(REPO_ROOT))
    import query_config
    ids.update(query_config.ALL_QUERIES.values())
    vq = REPO_ROOT / "qbr_generator" / "verified_queries.json"
    if vq.exists():
        ids.update(v["query_id"] for v in json.loads(vq.read_text()).values())
    return ids


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    r = Redash()

    for ds_id, name in KEY_DATASOURCES.items():
        try:
            schema = r.schema(ds_id)
        except Exception as e:
            print(f"ds {ds_id} ({name}): schema FAILED — {e}")
            continue
        out = RAW / f"ds_{ds_id}_schema.json"
        out.write_text(json.dumps({"id": ds_id, "name": name, "schema": schema},
                                  indent=1), encoding="utf-8")
        print(f"ds {ds_id} ({name}): {len(schema)} tables -> {out.name}")

    # Every query we consider verified/catalogued, plus anything named Propel
    ids = known_query_ids()
    for q in r.catalog(search="Propel"):
        if not q["is_archived"]:
            ids.add(q["id"])

    queries = {}
    for qid in sorted(ids):
        try:
            q = r.get_query(qid)
        except Exception as e:
            print(f"query {qid}: FAILED — {e}")
            continue
        params = [p.get("name") for p in
                  (q.get("options") or {}).get("parameters", [])]
        queries[qid] = {
            "id": qid, "name": q["name"], "ds": q["data_source_id"],
            "archived": q["is_archived"], "params": params,
            "description": q.get("description") or "",
            "tables": sorted(set(re.findall(
                r"(?:from|join)\s+`?([a-zA-Z_][\w.]*)`?", q["query"], re.I))),
            "sql": q["query"],
        }
    out = RAW / "queries.json"
    out.write_text(json.dumps(queries, indent=1), encoding="utf-8")
    print(f"{len(queries)} queries -> {out.name}")


if __name__ == "__main__":
    main()
