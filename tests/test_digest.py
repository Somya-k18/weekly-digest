"""
Automated tests for digest.py
=============================
These are the 24 "simulated" test cases from TESTING.md (IDs FC-, AI-, RN-, RS-, DL-).
They use fake feeds and a fake Gemini API, so they need no internet, no API key
and no email account. Failures such as 503s and timeouts are triggered on purpose.

Run from the project folder (Windows):
    py -m unittest -v                  # nothing to install
    py -m pip install pytest           # optional
    py -m pytest -v                    # same tests, pytest's output
"""
import io
import json
import os
import sys
import tempfile
import time
import unittest
import urllib.error
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import digest  # noqa: E402  (needs the path line above)


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------
def rfc822(dt):
    return dt.strftime("%a, %d %b %Y %H:%M:%S GMT")


def make_rss(items):
    """items: list of (title, link, description, datetime-or-None). Link/date may be None."""
    parts = []
    for title, link, desc, date in items:
        parts.append("<item>")
        parts.append(f"<title>{title}</title>")
        if link:
            parts.append(f"<link>{link}</link>")
        parts.append(f"<description>{desc}</description>")
        if date:
            parts.append(f"<pubDate>{rfc822(date)}</pubDate>")
        parts.append("</item>")
    return ('<?xml version="1.0"?><rss version="2.0"><channel>' + "".join(parts) + "</channel></rss>").encode()


def make_cfg(**overrides):
    cfg = {
        "newsletter_name": "Test Letter", "reader_profile": "A QA tester", "model": "main",
        "fallback_models": [], "days_back": 8, "items_per_topic": 2,
        "topics": [{"name": "One", "feeds": [{"name": "Feed A", "url": "https://feed.example/a"}]}],
    }
    cfg.update(overrides)
    return cfg


def good_pick(idx=0, pricing="Free"):
    return {"id": idx, "title": "Picked", "summary": "s", "pricing": pricing,
            "pricing_note": "n", "how_to_use": "h"}


class FakeResponse(io.BytesIO):
    """Stands in for the object urllib returns; carries a valid Gemini JSON reply."""
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def gemini_ok():
    body = {"candidates": [{"content": {"parts": [{"text": json.dumps({"items": []})}]}}]}
    return FakeResponse(json.dumps(body).encode())


def http_503():
    return urllib.error.HTTPError("https://x", 503, "Service Unavailable", {}, io.BytesIO(b'{"error": "busy"}'))


class Base(unittest.TestCase):
    """Common setup: no real sleeping, private seen-file, API key present, fresh time budget."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.now = datetime.now(timezone.utc)
        patches = [
            mock.patch.object(digest.time, "sleep", lambda seconds: None),
            mock.patch.object(digest, "SEEN_FILE", Path(self.tmp.name) / "seen.json"),
            mock.patch.object(digest, "START_TIME", time.time()),
            mock.patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"}),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def feeds(self, mapping_or_bytes):
        """Fake http_get. Pass bytes (same for every URL) or {url: bytes-or-Exception}."""
        def fake(url, timeout=25):
            data = mapping_or_bytes if isinstance(mapping_or_bytes, bytes) else mapping_or_bytes[url]
            if isinstance(data, Exception):
                raise data
            return data
        p = mock.patch.object(digest, "http_get", fake)
        p.start()
        self.addCleanup(p.stop)

    def collect(self, topic, cfg=None):
        return digest.collect_candidates(cfg or {"days_back": 8}, topic, set(), self.now)


# --------------------------------------------------------------------------
# Feed collection (FC)
# --------------------------------------------------------------------------
class TestFeedCollection(Base):
    def test_fc01_rss_parsed_and_html_stripped(self):
        xml = make_rss([("Tool A &amp; more", "https://a.example/1",
                         "&lt;p&gt;Hello &lt;b&gt;world&lt;/b&gt; testing tool&lt;/p&gt;", self.now)])
        entry = digest.parse_feed(xml)[0]
        self.assertEqual(entry["title"], "Tool A & more")
        self.assertEqual(entry["link"], "https://a.example/1")
        self.assertEqual(entry["summary"], "Hello world testing tool")
        self.assertIsNotNone(entry["date"])

    def test_fc02_atom_youtube_entry(self):
        xml = ('<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom" '
               'xmlns:media="http://search.yahoo.com/mrss/"><entry><title>Video B</title>'
               '<link rel="alternate" href="https://www.youtube.com/watch?v=aqz-KE-bpKQ"/>'
               f'<published>{self.now.isoformat()}</published>'
               '<media:group><media:description>Vid desc agent</media:description></media:group>'
               '</entry></feed>').encode()
        entry = digest.parse_feed(xml)[0]
        self.assertEqual(entry["link"], "https://www.youtube.com/watch?v=aqz-KE-bpKQ")
        self.assertIn("Vid desc agent", entry["summary"])
        self.assertIsNotNone(entry["date"])
        self.assertEqual(digest.youtube_id(entry["link"]), "aqz-KE-bpKQ")

    def test_fc03_old_items_excluded(self):
        old = self.now - timedelta(days=60)
        self.feeds(make_rss([("New", "https://a.example/new", "d", self.now),
                             ("Old", "https://a.example/old", "d", old)]))
        topic = {"feeds": [{"name": "A", "url": "u"}]}
        titles = [c["title"] for c in self.collect(topic)]
        self.assertEqual(titles, ["New"])

    def test_fc04_keyword_filter_on_broad_feed(self):
        self.feeds(make_rss([("About agents", "https://a.example/1", "an agent framework", self.now),
                             ("About cooking", "https://a.example/2", "pasta recipe", self.now)]))
        topic = {"keywords": ["agent"], "feeds": [{"name": "Broad", "url": "u", "filter": True}]}
        titles = [c["title"] for c in self.collect(topic)]
        self.assertEqual(titles, ["About agents"])

    def test_fc05_unreachable_feed_is_skipped(self):
        self.feeds({"good": make_rss([("Good", "https://a.example/1", "d", self.now)]),
                    "dead": OSError("blocked")})
        topic = {"feeds": [{"name": "Dead", "url": "dead"}, {"name": "Good", "url": "good"}]}
        self.assertEqual([c["title"] for c in self.collect(topic)], ["Good"])

    def test_fc06_invalid_xml_is_skipped(self):
        self.feeds(b"<html>this is not a feed")
        topic = {"feeds": [{"name": "Bad", "url": "u"}]}
        self.assertEqual(self.collect(topic), [])

    def test_fc07_item_without_date_kept_and_without_link_dropped(self):
        self.feeds(make_rss([("No date", "https://a.example/nd", "d", None),
                             ("No link", None, "d", self.now)]))
        topic = {"feeds": [{"name": "A", "url": "u"}]}
        self.assertEqual([c["title"] for c in self.collect(topic)], ["No date"])

    def test_fc08_real_config_loads_with_required_fields(self):
        cfg = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))
        for key in ("newsletter_name", "model", "reader_profile", "topics"):
            self.assertIn(key, cfg)
        self.assertGreaterEqual(len(cfg["topics"]), 1)
        for topic in cfg["topics"]:
            self.assertTrue(topic.get("name"))
            self.assertGreaterEqual(len(topic["feeds"]), 1)
            for feed in topic["feeds"]:
                self.assertTrue(feed.get("name"))
                self.assertTrue(str(feed.get("url", "")).startswith("http"))


# --------------------------------------------------------------------------
# AI selection (AI)
# --------------------------------------------------------------------------
class TestAiSelection(Base):
    def run_issue(self, ai_reply, cfg=None, items=None):
        items = items or [("Tool A", "https://a.example/1", "testing", self.now)]
        self.feeds(make_rss(items))

        def fake_gemini(prompt, model, key, retries=5):
            if "tldr" in prompt:
                return {"tldr": ["a", "b", "c"], "pick_n": 0, "pick_reason": "r"}
            return ai_reply
        with mock.patch.object(digest, "gemini_json", fake_gemini):
            return digest.build_issue(cfg or make_cfg(), self.now)

    def test_ai01_invented_item_id_is_ignored(self):
        issue = self.run_issue({"items": [good_pick(0), good_pick(99)]})
        self.assertEqual(len(issue["sections"][0]["items"]), 1)

    def test_ai02_unknown_pricing_becomes_unknown(self):
        issue = self.run_issue({"items": [good_pick(0, pricing="WEIRD")]})
        self.assertEqual(issue["sections"][0]["items"][0]["pricing"], "Unknown")

    def test_ai03_links_come_from_the_feed(self):
        items = [("Tool A", "https://a.example/1", "testing", self.now),
                 ("Tool B", "https://a.example/2", "testing", self.now)]
        issue = self.run_issue({"items": [good_pick(0), good_pick(1)]}, items=items)
        feed_links = {"https://a.example/1", "https://a.example/2"}
        for item in issue["sections"][0]["items"]:
            self.assertIn(item["link"], feed_links)

    def test_ai04_featured_item_not_repeated_next_run(self):
        items = [("Tool A", "https://a.example/1", "testing", self.now),
                 ("Tool B", "https://a.example/2", "testing", self.now)]
        cfg = make_cfg(items_per_topic=1)
        first = self.run_issue({"items": [good_pick(0)]}, cfg=cfg, items=items)
        second = self.run_issue({"items": [good_pick(0)]}, cfg=cfg, items=items)
        link1 = first["sections"][0]["items"][0]["link"]
        link2 = second["sections"][0]["items"][0]["link"]
        self.assertNotEqual(link1, link2)


# --------------------------------------------------------------------------
# Rendering (RN)
# --------------------------------------------------------------------------
class TestRendering(Base):
    def test_rn01_demo_mode_writes_preview_file(self):
        old_cwd = os.getcwd()
        os.chdir(self.tmp.name)
        self.addCleanup(os.chdir, old_cwd)
        argv = ["digest.py", "--demo", "--config", str(ROOT / "config.yaml")]
        with mock.patch.object(sys, "argv", argv):
            digest.main()
        preview = Path(self.tmp.name) / "preview.html"
        self.assertTrue(preview.exists())
        self.assertIn("Sample", preview.read_text(encoding="utf-8"))

    def test_rn02_html_in_feed_text_is_escaped(self):
        issue = {"date_label": "d", "tldr": ["<script>alert(1)</script>"], "pick": None,
                 "sections": [{"name": "S", "emoji": "", "items": [{
                     "title": "<img src=x onerror=alert(1)>", "summary": "<script>x</script>",
                     "pricing": "Free", "pricing_note": "", "how_to_use": "",
                     "link": 'https://a.example/?a=1&b="2"', "source": "s", "video_id": ""}]}]}
        html_out = digest.render_html({"newsletter_name": "N"}, issue)
        self.assertNotIn("<script>", html_out)
        self.assertNotIn("<img src=x onerror", html_out)
        self.assertIn("&lt;script&gt;", html_out)

    def test_rn03_archive_index_order_and_empty_state(self):
        cfg = {"newsletter_name": "N"}
        page = digest.render_index(cfg, ["2026-12-07.html", "2026-11-30.html"])
        self.assertLess(page.index("2026-12-07"), page.index("2026-11-30"))
        self.assertIn("No issues yet", digest.render_index(cfg, []))

    def test_rn04_plain_text_version(self):
        issue = digest.demo_issue()
        issue["date_label"] = "4 December 2026"
        text = digest.render_plain({"newsletter_name": "N"}, issue)
        self.assertIn("TL;DR", text)
        self.assertIn("Sample Test Tool", text)
        self.assertIn("https://example.com", text)


# --------------------------------------------------------------------------
# Resilience (RS)
# --------------------------------------------------------------------------
class TestResilience(Base):
    def test_rs01_timeout_then_reset_then_success(self):
        seq = [TimeoutError("The read operation timed out"), ConnectionResetError("reset"), gemini_ok()]
        with mock.patch.object(digest.urllib.request, "urlopen", side_effect=seq) as urlopen:
            result = digest.gemini_json("prompt", "main", "key")
        self.assertEqual(result, {"items": []})
        self.assertEqual(urlopen.call_count, 3)

    def test_rs02_dns_error_then_503_then_success(self):
        seq = [urllib.error.URLError("dns failure"), http_503(), gemini_ok()]
        with mock.patch.object(digest.urllib.request, "urlopen", side_effect=seq) as urlopen:
            result = digest.gemini_json("prompt", "main", "key")
        self.assertEqual(result, {"items": []})
        self.assertEqual(urlopen.call_count, 3)

    def test_rs03_fallback_model_tried_then_clean_error(self):
        cfg = {"model": "main", "fallback_models": ["backup"]}
        with mock.patch.object(digest.urllib.request, "urlopen",
                               side_effect=TimeoutError("timed out")) as urlopen:
            with self.assertRaises(RuntimeError):  # a clean error, not a raw TimeoutError
                digest.ask_gemini(cfg, "prompt", "key")
        urls = [call.args[0].full_url for call in urlopen.call_args_list]
        self.assertTrue(any("models/main:" in u for u in urls))
        self.assertTrue(any("models/backup:" in u for u in urls))
        self.assertEqual(urlopen.call_count, 7)  # 5 tries on main + 2 on backup

    def _two_topic_cfg(self):
        return make_cfg(topics=[
            {"name": "One", "feeds": [{"name": "A", "url": "u1"}]},
            {"name": "Two", "feeds": [{"name": "B", "url": "u2"}]},
        ])

    def test_rs04_one_failed_topic_does_not_stop_the_others(self):
        self.feeds(make_rss([("Tool A", "https://a.example/1", "testing", self.now)]))

        def fake_gemini(prompt, model, key, retries=5):
            if "TOPIC: Two" in prompt:
                raise RuntimeError("HTTP 503")
            if "tldr" in prompt:
                return {"tldr": ["a", "b", "c"], "pick_n": 0, "pick_reason": "r"}
            return {"items": [good_pick(0)]}
        with mock.patch.object(digest, "gemini_json", fake_gemini):
            issue = digest.build_issue(self._two_topic_cfg(), self.now)
        one, two = issue["sections"]
        self.assertEqual(len(one["items"]), 1)
        self.assertEqual(two["items"], [])
        self.assertIn("could not be generated", two["note"])
        issue["date_label"] = "d"
        self.assertIn("could not be generated", digest.render_html(make_cfg(), issue))

    def test_rs05_failed_overview_still_produces_newsletter(self):
        self.feeds(make_rss([("Tool A", "https://a.example/1", "testing", self.now)]))

        def fake_gemini(prompt, model, key, retries=5):
            if "tldr" in prompt:
                raise RuntimeError("overview down")
            return {"items": [good_pick(0)]}
        with mock.patch.object(digest, "gemini_json", fake_gemini):
            issue = digest.build_issue(make_cfg(), self.now)
        self.assertEqual(len(issue["sections"][0]["items"]), 1)
        self.assertEqual(issue["tldr"], [])
        self.assertIsNone(issue["pick"])

    def test_rs06_ai_down_for_every_topic_exits_with_clear_message(self):
        self.feeds(make_rss([("Tool A", "https://a.example/1", "testing", self.now)]))
        with mock.patch.object(digest, "gemini_json", side_effect=RuntimeError("HTTP 503")):
            with self.assertRaises(SystemExit) as ctx:
                digest.build_issue(make_cfg(), self.now)
        self.assertIn("AI service was unavailable", str(ctx.exception))

    def test_rs07_time_budget_skips_further_ai_calls(self):
        expired = time.time() - (digest.TIME_BUDGET_SECONDS + 60)
        with mock.patch.object(digest, "START_TIME", expired):
            with mock.patch.object(digest.urllib.request, "urlopen") as urlopen:
                with self.assertRaises(RuntimeError):
                    digest.ask_gemini({"model": "main"}, "prompt", "key")
        urlopen.assert_not_called()


# --------------------------------------------------------------------------
# Delivery (DL)
# --------------------------------------------------------------------------
class TestDelivery(Base):
    def test_dl01_email_skipped_when_credentials_missing(self):
        for name in ("GMAIL_ADDRESS", "GMAIL_APP_PASSWORD", "EMAIL_TO"):
            os.environ.pop(name, None)  # restored automatically after each test
        sent = digest.send_email({"newsletter_name": "N"}, "subject", "<p>x</p>", "x")
        self.assertFalse(sent)


if __name__ == "__main__":
    unittest.main(verbosity=2)
