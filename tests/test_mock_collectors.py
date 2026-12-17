import os
import unittest
from unittest.mock import patch

from collectors import collect_ashby, collect_greenhouse, collect_lever


class MockCollectorTests(unittest.TestCase):
    def setUp(self):
        self.mock_env = patch.dict(os.environ, {"CAREERINTEL_MOCK_MODE": "true"})
        self.mock_env.start()
        self.collector_mode = patch("collectors.MOCK_MODE", True)
        self.collector_mode.start()

    def tearDown(self):
        self.collector_mode.stop()
        self.mock_env.stop()

    def test_each_source_returns_canonical_job(self):
        for source, collect in (
            ("greenhouse", collect_greenhouse),
            ("lever", collect_lever),
            ("ashby", collect_ashby),
        ):
            with self.subTest(source=source):
                jobs = collect("sample-board")
                self.assertEqual(len(jobs), 1)
                self.assertEqual(jobs[0]["source"], source)
                self.assertEqual(jobs[0]["state"], "active")
                self.assertTrue(jobs[0]["description_text"])
                self.assertIsInstance(jobs[0]["requirements"], list)


if __name__ == "__main__":
    unittest.main()
