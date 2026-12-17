import unittest

from job_contract import build_dedupe_key, make_canonical_job


class JobContractTests(unittest.TestCase):
    def test_canonical_job_keeps_geo_state_distinct_from_lifecycle(self):
        job = make_canonical_job({
            "source": "greenhouse", "external_id": "42", "company": "Acme",
            "title": "Engineer", "location_raw": "Austin, TX"
        }, {"state": "TX", "requirements": [{
            "text": "Python experience", "importance": "essential",
            "theme": "skills"
        }]})
        self.assertEqual(job["state_region"], "TX")
        self.assertEqual(job["state"], "active")
        self.assertEqual(job["requirements"][0]["importance"], "essential")

    def test_dedupe_key_distinguishes_location_and_team(self):
        chennai = build_dedupe_key("Acme", "Data Scientist", "Chennai", "AI")
        bangalore = build_dedupe_key("Acme", "Data Scientist", "Bangalore", "AI")
        different_team = build_dedupe_key("Acme", "Data Scientist", "Chennai", "ML")
        self.assertNotEqual(chennai, bangalore)
        self.assertNotEqual(chennai, different_team)

    def test_rejects_missing_identity(self):
        with self.assertRaises(ValueError):
            make_canonical_job({"source": "lever", "company": "Acme", "title": "QA"})


if __name__ == "__main__":
    unittest.main()
