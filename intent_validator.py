"""Business-intent checks that run before a generated query can reach Redash."""
from __future__ import annotations

import re


def validate_intent_sql(prompt, sql):
    p, q = prompt.lower(), sql.lower()
    errors = []
    checks = []

    def require(name, condition, message):
        checks.append({"name": name, "passed": bool(condition)})
        if not condition:
            errors.append(message)

    if "cancelled trip" in p or "canceled trip" in p:
        require("trip_grain", "trip_id" in q, "Cancelled-trip output must include trip_id.")
        require("cancelled_predicate", bool(re.search(r"trip_status\s*=\s*4|status[^\n]*(cancelled|canceled)", q)),
                "Cancelled-trip SQL must contain a grounded cancellation predicate.")
        require("row_level_output", not bool(re.search(r"select\s+count\s*\(", q)),
                "The prompt requests all trips, so aggregate-only output is invalid.")
        require("today_predicate", "today" not in p or bool(re.search(r"curdate\s*\(\)|current_date", q)),
                "A today request must contain an explicit current-date predicate.")
        require("cancellation_time", "today" not in p or bool(re.search(r"last_updated|stamp_updated|cancel", q)),
                "Today must apply to a cancellation/update timestamp, not journey or creation date.")
    elif "payout" in p and ("volume" in p or "percentage" in p or "ranked" in p):
        require("base_table", "ach_payouts" in q, "Payout ranking must be based on ach_payouts.")
        require("client_identity", "ach_company" in q and "company name" in q,
                "Payout ranking should include a grounded client/company identity mapping.")
        require("client_grouping", bool(re.search(r"group by\s+.*ach_company_id|group by\s+.*client", q, re.S)),
                "Payout ranking must group by client.")
        require("ranked_output", "row_number()" in q, "Payout ranking must include a rank column.")
        require("percentage_share", "%" in sql or "percent" in p, "Payout ranking must compute a percentage share.")
        require("not_row_count", not bool(re.search(r"select\s+count\s*\(\s*\*\s*\)", q)),
                "Payout ranking should not collapse to a generic row_count.")

    return {"status": "pass" if not errors else "fail", "checks": checks, "errors": errors}
