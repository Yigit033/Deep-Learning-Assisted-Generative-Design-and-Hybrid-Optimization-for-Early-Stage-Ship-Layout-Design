import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from ship_layout import deck_corpus as dc


class _Response(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


class SourceTests(unittest.TestCase):
    def test_sources_are_pinned_and_tiered(self):
        rows = dc.sources()
        self.assertEqual(len(rows), len({(r["item"], r["file"]) for r in rows}))
        self.assertEqual(len(rows), len({r["sha256"] for r in rows}))
        for r in rows:
            self.assertRegex(r["sha256"], r"^[0-9a-f]{64}$")
            self.assertIn(r["tier"], dc.TIERS)
            self.assertTrue(r["decks"] and r["evidence"])
            self.assertTrue(r["url"].startswith(dc.ARCHIVE + r["item"] + "/"))
            self.assertNotIn(" ", r["url"])
        self.assertEqual({r["tier"] for r in dc.sources("government")}, {"government"})

    def test_fetch_verifies_and_reuses_the_cache(self):
        data = b"sheet"
        good = hashlib.sha256(data).hexdigest()
        calls = []

        def opener(url, timeout):
            calls.append(url)
            return _Response(data)

        pinned = dc.SOURCES
        try:
            dc.SOURCES = [("item", "a b.jpg", good, ("main deck",), "government", "test")]
            with tempfile.TemporaryDirectory() as tmp:
                out = dc.fetch(tmp, opener=opener)
                self.assertEqual(Path(out[0]["path"]).read_bytes(), data)
                dc.fetch(tmp, opener=opener)
                self.assertEqual(calls, [dc.ARCHIVE + "item/a%20b.jpg"])
                Path(out[0]["path"]).write_bytes(b"tampered")
                with self.assertRaisesRegex(RuntimeError, "cached"):
                    dc.fetch(tmp, opener=opener)
            dc.SOURCES = [("item", "a.jpg", "0" * 64, ("main deck",), "government", "test")]
            with tempfile.TemporaryDirectory() as tmp:
                with self.assertRaisesRegex(RuntimeError, "pinned"):
                    dc.fetch(tmp, opener=opener)
                self.assertFalse((Path(tmp) / "item" / "a.jpg").exists())
        finally:
            dc.SOURCES = pinned


def saved(sha, rooms, seconds, accepted, discarded=0):
    return {"takeoff": {"sha256": sha}, "report": {},
            "tracing": {"schema": "takeoff-tracing-v1", "active_seconds": seconds, "actions": 0,
                        "accepted": accepted, "discarded": discarded, "rooms": rooms,
                        "source": "scan", "note": ""}}


class SummaryTests(unittest.TestCase):
    def test_cost_per_deck_and_projection(self):
        sha = dc.SOURCES[0][2]
        with tempfile.TemporaryDirectory() as tmp:
            a, b = Path(tmp) / "a.json", Path(tmp) / "b.json"
            a.write_text(json.dumps(saved(sha, 10, 1200, {"click": 6, "box": 3, "trace": 1}, 2)))
            b.write_text(json.dumps(saved("f" * 64, 20, 2400, {"click": 10, "box": 5, "trace": 5})))
            out = dc.summarize([a, b])
        self.assertEqual(out["deck_count"], 2)
        self.assertEqual(out["rooms"], 30)
        self.assertEqual(out["minutes_per_deck"], 30.0)
        self.assertEqual(out["seconds_per_room"], 120.0)
        self.assertEqual(out["accepted"], {"click": 16, "box": 8, "trace": 6})
        self.assertEqual(out["click_share"], round(16 / 30, 3))
        self.assertEqual(out["discard_rate"], round(2 / 32, 3))
        self.assertEqual(out["projected_hours"], {"100": 50.0, "200": 100.0, "300": 150.0})
        self.assertEqual(out["decks"][0]["source"], "/".join(dc.SOURCES[0][:2]))
        self.assertEqual(out["unpinned"], ["b.json"])

    def test_takeoff_without_tracing_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "old.json"
            p.write_text(json.dumps({"takeoff": {}, "report": {}}))
            with self.assertRaisesRegex(ValueError, "takeoff-tracing-v1"):
                dc.summarize([p])
            with self.assertRaises(ValueError):
                dc.summarize([])


if __name__ == "__main__":
    unittest.main()
