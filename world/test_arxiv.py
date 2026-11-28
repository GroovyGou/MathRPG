"""Tests for world/arxiv.py (MR-0035). No network: a hand-written Atom response stands in for arXiv's API.

    python3 world/test_arxiv.py
"""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("arxiv", HERE / "arxiv.py")
arxiv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(arxiv)

FIX = HERE / "fixtures" / "arxiv"
RESPONSE = (FIX / "response.xml").read_text(encoding="utf-8")


class FakeClock:
    def __init__(self):
        self.t, self.slept = 0.0, []

    def clock(self):
        return self.t

    def sleep(self, s):
        self.slept.append(s)
        self.t += s


def fake_fetcher(responses=None):
    calls = []

    def opener(url):
        calls.append(url)
        return (responses or [RESPONSE])[min(len(calls) - 1, len(responses or [RESPONSE]) - 1)]
    clock = FakeClock()
    return arxiv.Fetcher(opener=opener, clock=clock.clock, sleep=clock.sleep, log=lambda *_: None), calls, clock


class Ids(unittest.TestCase):
    def test_normalise_and_versions(self):
        self.assertEqual(arxiv.normalise("arXiv:2101.00001v2"), "2101.00001v2")
        self.assertEqual(arxiv.normalise("https://arxiv.org/pdf/2101.00001.pdf"), "2101.00001")
        self.assertEqual(arxiv.normalise("math/0101001"), "math/0101001")
        self.assertEqual(arxiv.normalise("math.NT/0101001v3"), "math.NT/0101001v3")
        self.assertIsNone(arxiv.normalise("10.1000/not-an-id"))
        self.assertEqual(arxiv.split_version("2101.00001v2"), ("2101.00001", 2))
        self.assertEqual(arxiv.split_version("math/0101001"), ("math/0101001", None))

    def test_collect_from_bib_and_provenance(self):
        with tempfile.TemporaryDirectory() as tmp:
            prov = Path(tmp) / "prov.json"
            prov.write_text(json.dumps({"files": {"Mathlib/X.lean": {"cites": [
                {"key": "Example2021", "arxiv": "2101.00001v2", "arxiv_from": "eprint"},
                {"key": "Other", "arxiv": "2404.00004"}, {"key": "NoId"}]}}}), encoding="utf-8")
            cited = arxiv.collect([FIX / "refs.bib"], prov)
        self.assertEqual(sorted(cited), ["2101.00001v2", "2202.00002", "2303.00003", "2404.00004", "math/0101001"])
        self.assertEqual(cited["2101.00001v2"], ["refs.bib:Example2021", "provenance:Example2021"])


class Parse(unittest.TestCase):
    def test_entries_fields_and_error_entry(self):
        got = arxiv.parse_feed(RESPONSE)
        self.assertEqual(sorted(got), ["2101.00001v2", "2202.00002v5", "math/0101001v1"])
        p = got["2101.00001v2"]
        self.assertEqual((p["id"], p["version"]), ("2101.00001", 2))
        self.assertEqual(p["title"], "An Invented Title over Two Lines")
        self.assertEqual(p["abstract"], "An invented abstract. It spans lines.")
        self.assertEqual((p["doi"], p["journal_ref"], p["primary_category"]),
                         ("10.0000/invented.1", "Invented J. 1 (2021) 1-2", "math.NT"))
        self.assertEqual(p["categories"], ["math.NT", "math.AG"])
        self.assertIsNone(got["2202.00002v5"]["doi"])

    def test_same_name_authors_stay_apart(self):
        p = arxiv.parse_feed(RESPONSE)["2101.00001v2"]
        self.assertEqual(p["authors"], ["Ada Example", "Ada Example", "Bo Sample"])


class Fetching(unittest.TestCase):
    def test_versions_requested_as_cited_and_missing_ids_recorded(self):
        cited = arxiv.collect([FIX / "refs.bib"], None)
        fetcher, calls, _ = fake_fetcher()
        doc = arxiv.fetch(cited, arxiv.load(Path("/nonexistent/x.json")), fetcher)
        self.assertEqual(len(calls), 1)
        self.assertIn("id_list=2101.00001v2%2C2202.00002%2C2303.00003%2Cmath%2F0101001", calls[0])
        self.assertEqual(doc["papers"]["2101.00001v2"]["version"], 2)          # the cited version
        self.assertEqual(doc["papers"]["2202.00002"]["version"], 5)            # no version cited: the latest
        self.assertEqual(sorted(doc["not_found"]), ["2303.00003"])
        self.assertEqual(doc["papers"]["math/0101001"]["cited_in"], ["refs.bib:Old2001"])
        self.assertIn("CC0", doc["licence"])

    def test_cache_prevents_a_second_fetch(self):
        cited = arxiv.collect([FIX / "refs.bib"], None)
        fetcher, calls, _ = fake_fetcher()
        doc = arxiv.fetch(cited, arxiv.load(Path("/nonexistent/x.json")), fetcher)
        again = arxiv.fetch(cited, json.loads(arxiv.dump(doc)), fetcher)
        self.assertEqual(len(calls), 1)
        self.assertEqual(arxiv.dump(again), arxiv.dump(doc))

    def test_batches_and_three_second_spacing(self):
        cited = {f"2101.{i:05d}": ["x"] for i in range(120)}
        fetcher, calls, clock = fake_fetcher()
        arxiv.fetch(cited, arxiv.load(Path("/nonexistent/x.json")), fetcher)
        self.assertEqual(len(calls), 3)                                        # 50 + 50 + 20
        self.assertEqual(clock.slept, [3.0, 3.0])
        self.assertTrue(all("max_results=" in c for c in calls))

    def test_429_waits_retry_after_then_backoff_and_finally_gives_up(self):
        import email.message
        import urllib.error
        answers = []

        def opener(url):
            answers.append(url)
            if len(answers) <= 2:
                h = email.message.Message()
                if len(answers) == 1:
                    h["Retry-After"] = "7"
                raise urllib.error.HTTPError(url, 429, "Too Many Requests", h, None)
            return RESPONSE
        clock = FakeClock()
        f = arxiv.Fetcher(opener=opener, clock=clock.clock, sleep=clock.sleep, log=lambda *_: None)
        self.assertIn("<feed", f.get(["2101.00001v2"]))
        self.assertEqual(f.requests, 3)
        self.assertIn(7.0, clock.slept)                                       # the server's Retry-After
        self.assertIn(arxiv.BACKOFF[1], clock.slept)                          # then the second pause

        def always(url):
            raise urllib.error.HTTPError(url, 429, "Too Many Requests", email.message.Message(), None)
        g = arxiv.Fetcher(opener=always, clock=clock.clock, sleep=clock.sleep, log=lambda *_: None)
        with self.assertRaises(urllib.error.HTTPError):
            g.get(["x"])
        self.assertEqual(g.requests, len(arxiv.BACKOFF) + 1)

    def test_client_name_is_generic(self):
        self.assertNotIn("@", arxiv.USER_AGENT)
        self.assertTrue(arxiv.API.startswith("https://export.arxiv.org/"))


if __name__ == "__main__":
    unittest.main()
