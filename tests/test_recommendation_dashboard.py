"""Recommendation URL settings via the same local-only writeback boundary."""
import json
import os
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import serve
import export_web_data as export
import recommendations

URL = "https://www.zhaopin.com/jobs/?jl=538&pageMode=recommend"


class RecommendationDashboard(unittest.TestCase):
    def setUp(self):
        self.temp = self.enterContext(tempfile.TemporaryDirectory(prefix="recommendation-api-"))
        self.root = Path(self.temp)
        for user in ("测试甲", "测试乙"):
            (self.root / "users" / user / "job_scraper").mkdir(parents=True)
        (self.root / ".active_user").write_text("测试甲", encoding="utf-8")
        self.enterContext(patch.object(serve, "ROOT", self.root))
        self.enterContext(patch.object(serve, "_PINNED_USER", None))
        self.enterContext(patch.object(serve, "refresh_if_stale"))
        self.enterContext(patch.object(export, "ROOT", self.root))
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), serve.Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def post(self, body, origin=None):
        headers = {"Content-Type": "application/json"}
        if origin:
            headers["Origin"] = origin
        req = Request(f"http://127.0.0.1:{self.server.server_address[1]}/api/recommendations",
                      data=json.dumps(body).encode(), headers=headers, method="POST")
        try:
            with urlopen(req, timeout=10) as response:
                return response.status, json.loads(response.read())
        except HTTPError as exc:
            with exc:
                return exc.code, json.loads(exc.read())

    def test_saved_filters_are_user_scoped_and_exported_independent_of_keywords(self):
        self.assertIsNone(recommendations.load_preferences("测试甲", self.root)["智联"])
        other = {"猎聘": False, "BOSS": False, "智联": True, "前程无忧": False}
        keyword_file = self.root / "users/测试甲/job_scraper/portals.json"
        keyword_file.write_text(json.dumps(other, ensure_ascii=False), encoding="utf-8")
        before = keyword_file.read_bytes()
        code, body = self.post({"name": "智联", "url": URL, "user": "测试甲", "token": serve.TOKEN})
        self.assertEqual(code, 200, body)
        self.assertEqual(body["url"], URL)
        self.assertEqual(keyword_file.read_bytes(), before)
        self.assertIsNone(recommendations.load_preferences("测试乙", self.root)["智联"])
        rows = {r["name"]: r for r in export.portal_rows("测试甲", {}, [], [])}
        for key, default in recommendations.DEFAULT_URLS.items():
            self.assertEqual(rows[key]["recommendationDefaultUrl"], default)
            self.assertEqual(rows[key]["recommendationUrl"], URL if key == "智联" else default)
            self.assertEqual(rows[key]["enabled"], other[key])
        file = recommendations.preferences_path("测试甲", self.root)
        os.utime(file, (file.stat().st_atime, 2000000000))
        self.assertEqual(serve.sources_mtime("测试甲"), 2000000000)
        code, body = self.post({"name": "智联", "url": "", "user": "测试甲", "token": serve.TOKEN})
        self.assertEqual(code, 200, body)
        self.assertIsNone(body["url"])
        self.assertIsNone(recommendations.load_preferences("测试甲", self.root)["智联"])

    def test_endpoint_rejects_invalid_and_unapproved_mutations(self):
        args = {"name":"智联", "url":URL, "user":"测试甲", "token":serve.TOKEN}
        for patch_data, origin, expected in (
            ({"token":"bad"}, None, 403), ({}, "https://evil.example", 403),
            ({"user":"测试乙"}, None, 409), ({"name":"猎聘"}, None, 400),
            ({"url":"https://evil.example/jobs?pageMode=recommend"}, None, 400),
            ({"url":None}, None, 400), ({"url":"https://www.zhaopin.com/jobs/?jl=538&pageMode=recommend&token=secret"}, None, 400),
        ):
            code, body = self.post({**args, **patch_data}, origin)
            self.assertEqual(code, expected, body)
            self.assertFalse(recommendations.preferences_path("测试甲", self.root).exists())

    def test_discovery_ignores_saved_url_and_parameters(self):
        entry = {"recommendation": {"site":"BOSS", "source":"personalized", "date":"2026-12-24", "url":"https://example.com/?secret=ignored"}}
        exported = export.recommendation_discovery(entry)
        self.assertEqual(exported, {"type":"recommendation", "site": "BOSS 直聘", "date":"2026-12-24"})
        self.assertIsNone(export.recommendation_discovery({"recommendation": {"site":"BOSS", "source":"keyword"}}))
