import csv
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from data_analyst_agent.redash_toolkit.redash_client import (
    Redash,
    RedashError,
    redash_settings,
    validate_read_only_sql,
)


class SqlSafetyTests(unittest.TestCase):
    def test_allows_select_cte_and_comments(self):
        accepted = [
            "SELECT 1",
            "WITH x AS (SELECT 1 AS n) SELECT n FROM x;",
            "/* diagnostic */ SELECT * FROM example LIMIT 10",
            "-- safe\nEXPLAIN SELECT 1",
        ]
        for sql in accepted:
            with self.subTest(sql=sql):
                self.assertEqual(validate_read_only_sql(sql), sql)

    def test_rejects_mutation_and_multiple_statements(self):
        rejected = [
            "DELETE FROM users",
            "UPDATE users SET active = 0",
            "DROP TABLE users",
            "SELECT 1; SELECT 2",
            "WITH x AS (DELETE FROM users RETURNING *) SELECT * FROM x",
            "SELECT * FROM users INTO OUTFILE '/tmp/x'",
        ]
        for sql in rejected:
            with self.subTest(sql=sql), self.assertRaises(RedashError):
                validate_read_only_sql(sql)


class ConfigurationTests(unittest.TestCase):
    def test_environment_overrides_config_file(self):
        with tempfile.TemporaryDirectory() as temp:
            config = Path(temp) / ".redash_config"
            config.write_text("REDASH_URL=https://file.example\nREDASH_API_KEY=file-key\n")
            with patch.dict(os.environ, {
                "REDASH_URL": "https://env.example",
                "REDASH_API_KEY": "env-key",
            }, clear=False):
                self.assertEqual(redash_settings(config), ("https://env.example", "env-key"))

    def test_missing_key_fails_closed(self):
        with tempfile.TemporaryDirectory() as temp:
            config = Path(temp) / "missing"
            with patch.dict(os.environ, {}, clear=True), self.assertRaises(RedashError):
                redash_settings(config)


class FakeRedash(Redash):
    def __init__(self):
        super().__init__(url="https://example.invalid", api_key="test")
        self.posts = []

    def _post(self, path, payload=None, timeout=60):
        self.posts.append((path, payload))
        return {"id": 42, "name": "Draft", "is_draft": payload.get("is_draft", True)}

    def _result_rows(self, query_result_id):
        return {
            "query_result_id": query_result_id,
            "columns": ["name", "amount"],
            "column_metadata": [],
            "rows": [{"name": "A, Inc.", "amount": 12.5}, {"name": "Cafe", "amount": 0}],
        }


class LifecycleAndExportTests(unittest.TestCase):
    def test_create_is_draft_by_default(self):
        client = FakeRedash()
        client.create_query("Draft", 3, "SELECT 1")
        self.assertEqual(len(client.posts), 1)
        self.assertEqual(client.posts[0][0], "/api/queries")

    def test_publish_is_explicit(self):
        client = FakeRedash()
        client.create_query("Published", 3, "SELECT 1", publish=True)
        self.assertEqual(client.posts[-1], ("/api/queries/42", {"is_draft": False}))

    def test_exact_result_csv_export(self):
        client = FakeRedash()
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "result.csv"
            manifest = client.export_result_csv(987, output)
            with output.open(encoding="utf-8-sig", newline="") as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual(manifest["query_result_id"], 987)
            self.assertEqual(manifest["row_count"], 2)
            self.assertEqual(rows[0]["name"], "A, Inc.")
            self.assertTrue(Path(manifest["manifest_path"]).exists())
            self.assertEqual(len(manifest["sha256"]), 64)


if __name__ == "__main__":
    unittest.main()
