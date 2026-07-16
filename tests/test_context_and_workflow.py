import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from data_analyst_agent.analyst import infer_spec, validate_sql_file
from data_analyst_agent.context_engine import ContextEngine
from data_analyst_agent.redash_toolkit.redash_client import RedashError


HOTEL_PROMPT = (
    "For client 1388 from 2026-04-01 to 2026-06-30, find non-contracted hotel "
    "properties by city with at least 15 room nights and 5 percent savings using "
    "booking transaction date. Return a CSV."
)


class RetrievalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pack = ContextEngine().retrieve(HOTEL_PROMPT, exclude_query_ids=[5376])

    def test_retrieves_hotel_contract_metric(self):
        self.assertEqual(self.pack["metrics"][0]["id"], "hotel_contract_negotiation_opportunity")
        self.assertEqual(self.pack["metrics"][0]["datasource_id"], 3)

    def test_holdout_query_is_not_leaked(self):
        self.assertNotIn(5376, self.pack["metrics"][0].get("baseline_query_ids", []))
        self.assertNotIn(5376, [query["id"] for query in self.pack["golden_queries"]])
        serialized = json.dumps(self.pack)
        self.assertNotIn('"id": 5376', serialized)

    def test_tables_are_limited_to_primary_datasource(self):
        self.assertTrue(self.pack["tables"])
        self.assertEqual({table["datasource_id"] for table in self.pack["tables"]}, {3})

    def test_spec_extracts_material_constraints(self):
        spec = infer_spec(HOTEL_PROMPT, self.pack)
        self.assertEqual(spec["client_scope"]["client_id"], 1388)
        self.assertEqual(spec["time_scope"]["start_date"], "2026-04-01")
        self.assertEqual(spec["time_scope"]["end_date"], "2026-06-30")
        self.assertEqual(spec["thresholds"]["minimum_nights"], 15)
        self.assertEqual(spec["thresholds"]["savings_rate"], 0.05)
        self.assertTrue(spec["requested_csv"])


class SqlGroundingTests(unittest.TestCase):
    def test_known_context_table_passes(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            sql = root / "query.sql"
            context = root / "context.json"
            sql.write_text("SELECT seqNumber FROM financials.lc_travel_details", encoding="utf-8")
            context.write_text(json.dumps({"tables": [
                {"table": "financials.lc_travel_details", "columns": ["seqNumber"]}
            ]}), encoding="utf-8")
            result = validate_sql_file(sql, context)
            self.assertEqual(result["status"], "pass")

    def test_mutation_fails(self):
        with tempfile.TemporaryDirectory() as temp:
            sql = Path(temp) / "query.sql"
            sql.write_text("DELETE FROM booking_data", encoding="utf-8")
            with self.assertRaises(RedashError):
                validate_sql_file(sql)


if __name__ == "__main__":
    unittest.main()
