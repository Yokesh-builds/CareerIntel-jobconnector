import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from collectors import get_lever_postings


class LeverPaginationTests(unittest.TestCase):
    def test_fetches_all_pages_until_a_short_page(self):
        first_page = [{"id": str(index)} for index in range(100)]
        second_page = [{"id": "last"}]
        with patch("collectors.get_json", side_effect=[first_page, second_page]) as get_json:
            postings = get_lever_postings("example", page_size=100)

        self.assertEqual(len(postings), 101)
        self.assertEqual(postings[-1]["id"], "last")
        query_pages = [
            parse_qs(urlsplit(call.args[0]).query)
            for call in get_json.call_args_list
        ]
        self.assertEqual([int(query["skip"][0]) for query in query_pages], [0, 100])
        self.assertTrue(all(int(query["limit"][0]) == 100 for query in query_pages))


if __name__ == "__main__":
    unittest.main()
