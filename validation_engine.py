"""Deterministic result validators for certified analyst artifacts."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path


HOTEL_COLUMNS = [
    "Recommended Property to Negotiate",
    "City",
    "Non-Contracted Bookings",
    "Total Non-Contracted Nights",
    "Total Non-Contracted Spend (USD)",
    "Potential Savings (USD)",
]
WEEKLY_SBT_COLUMNS = [
    "Week Start",
    "Travel Vertical",
    "Modified Legs",
    "Self-Service Modified Legs",
    "Modification SBT (%)",
]
CANCELLED_TRIP_COLUMNS = ["Trip ID", "Client ID", "Client Name", "Cancelled/Updated At", "Trip Status"]


def validate_cancelled_trips_csv(path, expected_date=None):
    expected_date = expected_date or date.today().isoformat()
    with Path(path).open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        rows, columns = list(reader), reader.fieldnames or []
    errors = []
    missing = [column for column in CANCELLED_TRIP_COLUMNS if column not in columns]
    if missing:
        errors.append({"check": "required_columns", "missing": missing})
    trip_ids = [row.get("Trip ID", "").strip() for row in rows]
    if any(not value for value in trip_ids):
        errors.append({"check": "trip_id_not_null"})
    if len(trip_ids) != len(set(trip_ids)):
        errors.append({"check": "unique_trip_grain"})
    bad_status = [i + 2 for i, row in enumerate(rows) if row.get("Trip Status", "").lower() != "cancelled"]
    if bad_status:
        errors.append({"check": "cancelled_status", "csv_rows": bad_status[:20]})
    bad_dates = [i + 2 for i, row in enumerate(rows)
                 if not row.get("Cancelled/Updated At", "").startswith(expected_date)]
    if bad_dates:
        errors.append({"check": "today_timestamp", "csv_rows": bad_dates[:20], "expected": expected_date})
    return {"status": "pass" if not errors else "fail", "errors": errors,
            "warnings": [], "row_count": len(rows), "validator": "cancelled_trips"}


def sha256_file(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def decimal(row, column):
    try:
        return Decimal(str(row[column]))
    except (InvalidOperation, KeyError) as error:
        raise ValueError(f"Invalid numeric value in {column}: {row.get(column)!r}") from error


def validate_hotel_contract_csv(path, minimum_nights=15, savings_rate=Decimal("0.05")):
    path = Path(path)
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        rows = list(reader)
        columns = reader.fieldnames or []

    errors = []
    warnings = []
    missing = [column for column in HOTEL_COLUMNS if column not in columns]
    if missing:
        errors.append({"check": "required_columns", "missing": missing})

    seen = set()
    for index, row in enumerate(rows, start=2):
        if missing:
            break
        key = (row["City"].strip().lower(), row["Recommended Property to Negotiate"].strip().lower())
        if key in seen:
            errors.append({"check": "duplicate_grain", "csv_row": index, "key": key})
        seen.add(key)
        nights = decimal(row, "Total Non-Contracted Nights")
        spend = decimal(row, "Total Non-Contracted Spend (USD)")
        savings = decimal(row, "Potential Savings (USD)")
        bookings = decimal(row, "Non-Contracted Bookings")
        if nights < minimum_nights:
            errors.append({"check": "minimum_nights", "csv_row": index, "value": str(nights)})
        if spend <= 0:
            errors.append({"check": "positive_spend", "csv_row": index, "value": str(spend)})
        if bookings <= 0:
            errors.append({"check": "positive_bookings", "csv_row": index, "value": str(bookings)})
        expected = (spend * savings_rate).quantize(Decimal("0.01"))
        if abs(savings - expected) > Decimal("0.01"):
            errors.append({
                "check": "savings_formula", "csv_row": index,
                "actual": str(savings), "expected": str(expected),
            })
        if row["City"].strip().lower() in {"united states", "usa", "florida"}:
            warnings.append({
                "check": "generic_city_value", "csv_row": index, "value": row["City"],
            })

    return {
        "artifact": str(path.resolve()),
        "sha256": sha256_file(path),
        "row_count": len(rows),
        "columns": columns,
        "checks": {
            "required_columns": not missing,
            "unique_city_property_grain": not any(e["check"] == "duplicate_grain" for e in errors),
            "minimum_nights": not any(e["check"] == "minimum_nights" for e in errors),
            "positive_values": not any(e["check"] in {"positive_spend", "positive_bookings"} for e in errors),
            "savings_formula": not any(e["check"] == "savings_formula" for e in errors),
        },
        "errors": errors,
        "warnings": warnings,
        "status": "pass" if not errors else "fail",
    }


def validate_weekly_sbt_csv(path):
    path = Path(path)
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        rows = list(reader)
        columns = reader.fieldnames or []
    errors = []
    warnings = []
    missing = [column for column in WEEKLY_SBT_COLUMNS if column not in columns]
    if missing:
        errors.append({"check": "required_columns", "missing": missing})
    seen = set()
    verticals = {"Overall", "Flight", "Hotel", "Car"}
    for index, row in enumerate(rows, start=2):
        if missing:
            break
        key = (row["Week Start"], row["Travel Vertical"])
        if key in seen:
            errors.append({"check": "duplicate_week_vertical", "csv_row": index, "key": key})
        seen.add(key)
        total = decimal(row, "Modified Legs")
        self_service = decimal(row, "Self-Service Modified Legs")
        percentage = decimal(row, "Modification SBT (%)")
        if total <= 0 or self_service < 0 or self_service > total:
            errors.append({
                "check": "count_bounds", "csv_row": index,
                "modified": str(total), "self_service": str(self_service),
            })
        expected = (self_service * Decimal("100") / total).quantize(Decimal("0.01"))
        if abs(percentage - expected) > Decimal("0.01"):
            errors.append({
                "check": "percentage_formula", "csv_row": index,
                "actual": str(percentage), "expected": str(expected),
            })
        if row["Travel Vertical"] not in verticals:
            errors.append({
                "check": "travel_vertical", "csv_row": index,
                "value": row["Travel Vertical"],
            })
    weeks = sorted({row.get("Week Start") for row in rows})
    for week in weeks:
        week_rows = [row for row in rows if row.get("Week Start") == week]
        overall = [row for row in week_rows if row.get("Travel Vertical") == "Overall"]
        if len(overall) != 1:
            errors.append({"check": "weekly_overall_row", "week": week, "count": len(overall)})
    if not rows:
        warnings.append({"check": "empty_result", "message": "No modifications in the selected period"})
    return {
        "artifact": str(path.resolve()),
        "sha256": sha256_file(path),
        "row_count": len(rows),
        "columns": columns,
        "errors": errors,
        "warnings": warnings,
        "status": "pass" if not errors else "fail",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", choices=["hotel-contract", "weekly-sbt"])
    parser.add_argument("--csv", required=True)
    parser.add_argument("--output")
    args = parser.parse_args()
    result = (validate_hotel_contract_csv(args.csv) if args.profile == "hotel-contract"
              else validate_weekly_sbt_csv(args.csv))
    rendered = json.dumps(result, indent=2, ensure_ascii=False)
    if args.output:
        Path(args.output).write_text(rendered + "\n", encoding="utf-8")
    print(rendered)
    raise SystemExit(0 if result["status"] == "pass" else 1)


if __name__ == "__main__":
    main()
