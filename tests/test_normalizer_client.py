import os
import unittest
from unittest.mock import Mock, patch

from normalizer_client import NormalizerError, normalize_job


class NormalizerClientTests(unittest.TestCase):
    def test_posts_mathan_request_and_adapts_direct_response(self):
        response = Mock()
        response.json.return_value = {
            "job_id": "42",
            "title": "Senior Engineer",
            "organization": "Acme",
            "location": "Chennai, India",
            "salary": None,
            "requirements": [{
                "requirement_id": "req-1",
                "text": "Experience with Python",
                "priority": "essential",
                "category": "skills",
                "source_text": "Experience with Python",
                "source_start": 0,
                "source_end": 22
            }],
            "normalized_text": "Experience with Python"
        }
        with patch.dict(os.environ, {
            "CAREERINTEL_MOCK_MODE": "false",
            "MATHAN_NORMALIZER_URL": "http://normalizer.test/normalize/job"
        }), patch("normalizer_client.requests.post", return_value=response) as post:
            result = normalize_job("Job text", {
                "source": "greenhouse", "board_id": "sample-board",
                "external_id": "42"
            })

        self.assertEqual(result["title"], "Senior Engineer")
        self.assertEqual(result["company"], "Acme")
        self.assertEqual(result["location_raw"], "Chennai, India")
        self.assertEqual(result["requirements"][0]["importance"], "essential")
        self.assertEqual(result["requirements"][0]["theme"], "skills")
        self.assertEqual(post.call_args.kwargs["json"], {
            "text": "Job text", "job_id": "greenhouse:sample-board:42"
        })

    def test_live_mode_requires_normalizer_address(self):
        with patch.dict(os.environ, {
            "CAREERINTEL_MOCK_MODE": "false",
            "MATHAN_NORMALIZER_URL": ""
        }):
            with self.assertRaises(NormalizerError):
                normalize_job("Job text", {})


if __name__ == "__main__":
    unittest.main()
