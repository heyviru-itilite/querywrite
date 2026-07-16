import csv
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from data_analyst_agent.validation_engine import (
    HOTEL_COLUMNS,
    WEEKLY_SBT_COLUMNS,
    validate_hotel_contract_csv,
    validate_weekly_sbt_csv,
)


class HotelValidationTests(unittest.TestCase):
    def write_csv(self, root, row):
        path = Path(root) / "result.csv"
        with path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=HOTEL_COLUMNS)
            writer.writeheader()
            if row:
                writer.writerow(row)
        return path

    def test_valid_result_passes(self):
        with tempfile.TemporaryDirectory() as temp:
            path = self.write_csv(temp, {
                HOTEL_COLUMNS[0]: "Hotel A", HOTEL_COLUMNS[1]: "Boston",
                HOTEL_COLUMNS[2]: 3, HOTEL_COLUMNS[3]: 15,
                HOTEL_COLUMNS[4]: "1000.00", HOTEL_COLUMNS[5]: "50.00",
            })
            self.assertEqual(validate_hotel_contract_csv(path)["status"], "pass")

    def test_bad_threshold_and_math_fail(self):
        with tempfile.TemporaryDirectory() as temp:
            path = self.write_csv(temp, {
                HOTEL_COLUMNS[0]: "Hotel A", HOTEL_COLUMNS[1]: "Boston",
                HOTEL_COLUMNS[2]: 1, HOTEL_COLUMNS[3]: 6,
                HOTEL_COLUMNS[4]: "1000.00", HOTEL_COLUMNS[5]: "500.00",
            })
            result = validate_hotel_contract_csv(path)
            self.assertEqual(result["status"], "fail")
            self.assertFalse(result["checks"]["minimum_nights"])
            self.assertFalse(result["checks"]["savings_formula"])


class WeeklySbtValidationTests(unittest.TestCase):
    def test_valid_weekly_result_passes(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "result.csv"
            with path.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=WEEKLY_SBT_COLUMNS)
                writer.writeheader()
                writer.writerow({
                    "Week Start": "2026-04-06", "Travel Vertical": "Overall",
                    "Modified Legs": 4, "Self-Service Modified Legs": 3,
                    "Modification SBT (%)": "75.00",
                })
                writer.writerow({
                    "Week Start": "2026-04-06", "Travel Vertical": "Flight",
                    "Modified Legs": 4, "Self-Service Modified Legs": 3,
                    "Modification SBT (%)": "75.00",
                })
            self.assertEqual(validate_weekly_sbt_csv(path)["status"], "pass")

    def test_missing_overall_fails(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "result.csv"
            with path.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=WEEKLY_SBT_COLUMNS)
                writer.writeheader()
                writer.writerow({
                    "Week Start": "2026-04-06", "Travel Vertical": "Flight",
                    "Modified Legs": 1, "Self-Service Modified Legs": 1,
                    "Modification SBT (%)": "100.00",
                })
            self.assertEqual(validate_weekly_sbt_csv(path)["status"], "fail")


if __name__ == "__main__":
    unittest.main()
