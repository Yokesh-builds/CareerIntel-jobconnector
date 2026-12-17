import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from database import _same_opening
from main import collect_and_store_all_jobs, select_boards


class WorkflowTests(unittest.TestCase):
    def test_limited_run_round_robins_sources(self):
        boards = [
            {"source": "greenhouse", "board": "gh1"},
            {"source": "greenhouse", "board": "gh2"},
            {"source": "lever", "board": "lv1"},
            {"source": "ashby", "board": "as1"},
        ]
        selected = select_boards(boards, 3)
        self.assertEqual([entry["source"] for entry in selected], [
            "greenhouse", "lever", "ashby"
        ])

    def test_one_board_failure_does_not_stop_remaining_boards(self):
        boards = [
            {"source": "greenhouse", "company": "A", "board": "a"},
            {"source": "lever", "company": "B", "board": "b"},
            {"source": "ashby", "company": "C", "board": "c"},
        ]

        def collector(board, company_name=None):
            if board == "b":
                raise RuntimeError("feed unavailable")
            return []

        with patch("main.initialize_database"), \
             patch("main.get_all_company_boards", return_value=boards), \
             patch.dict("main.COLLECTORS", {
                 "greenhouse": collector, "lever": collector, "ashby": collector
             }), \
             patch("main.save_jobs", return_value=(0, 0)), \
             patch("main.mark_missing_jobs_stale", return_value=0), \
             patch.dict(os.environ, {"CONNECTOR_REQUEST_DELAY_SECONDS": "0"}):
            summary = collect_and_store_all_jobs()

        self.assertEqual(summary["boards"], 3)
        self.assertEqual(len(summary["errors"]), 1)
        self.assertEqual(summary["errors"][0]["board_id"], "b")
        self.assertEqual([row["status"] for row in summary["board_results"]], [
            "success", "failed", "success"
        ])

    def test_duplicate_match_requires_same_location_and_team(self):
        first = SimpleNamespace(
            company="Acme", title="Senior Data Scientist", location_raw="Chennai, TN",
            city=None, state_region=None, country=None, team="AI", department=None
        )
        same = {
            "company": "Acme", "title": "Senior Data Scientist",
            "location_raw": "Chennai TN", "city": None, "state_region": None,
            "country": None, "team": "AI", "department": None
        }
        different_city = {**same, "location_raw": "Bengaluru, KA"}
        different_team = {**same, "team": "Platform"}
        self.assertTrue(_same_opening(first, same))
        self.assertFalse(_same_opening(first, different_city))
        self.assertFalse(_same_opening(first, different_team))

    def test_normalizer_warning_does_not_discard_public_jobs(self):
        boards = [{"source": "greenhouse", "company": "A", "board": "a"}]
        public_job = {
            "source": "greenhouse", "board_id": "a", "external_id": "123",
            "company": "A", "title": "Engineer", "_normalization_error": "service down"
        }
        saved = []

        def collector(board, company_name=None):
            return [dict(public_job)]

        def save(jobs):
            saved.extend(jobs)
            return (1, 0)

        with patch("main.initialize_database"), \
             patch("main.get_all_company_boards", return_value=boards), \
             patch.dict("main.COLLECTORS", {"greenhouse": collector}), \
             patch("main.save_jobs", side_effect=save), \
             patch("main.mark_missing_jobs_stale", return_value=0), \
             patch.dict(os.environ, {"CONNECTOR_REQUEST_DELAY_SECONDS": "0"}):
            summary = collect_and_store_all_jobs()

        self.assertEqual(summary["inserted"], 1)
        self.assertEqual(summary["normalization_failures"], 1)
        self.assertEqual(saved[0]["title"], "Engineer")
        self.assertNotIn("_normalization_error", saved[0])
        self.assertEqual(summary["board_results"][0]["status"], "success")


if __name__ == "__main__":
    unittest.main()
