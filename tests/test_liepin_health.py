import datetime as dt
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import portal_budget as pb
import liepin_health as health


class Recovery(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(patch.object(pb, "ROOT", Path(tmp.name)))
        pb.path_for("test").parent.mkdir(parents=True)
        self.now = dt.datetime.now().replace(microsecond=0)
        data = {}
        for lane in ["liepin-search", "liepin-browser"]:
            pb.block(data, lane, "被拦截", self.now - dt.timedelta(days=2))
        pb.save("test", data)
        self.cli = self.enterContext(patch.object(health, "_request"))
        self.enterContext(patch.object(pb, "gap_for", return_value=0))
        self.search = {"results": [{"url": "https://www.liepin.com/job/1987302475.shtml"}]}

    def test_partial_and_backoff(self):
        self.cli.side_effect = [self.search, {"code": "RATE_LIMITED"}]
        health.run("test")
        data = pb.load("test")
        info = health.status(data, self.now)
        self.assertIn("详情", info["message"])
        self.assertEqual(dt.datetime.fromisoformat(info["next"]) -
                         dt.datetime.fromisoformat(info["last"]), dt.timedelta(hours=48))
        health.run("test")
        self.assertEqual(self.cli.call_count, 2)
        for _ in range(2):
            self.cli.side_effect = [{"code": "RATE_LIMITED"}]
            health.run("test", manual=True)
            info = health.status(pb.load("test"), self.now)
            self.assertEqual(dt.datetime.fromisoformat(info["next"]) -
                             dt.datetime.fromisoformat(info["last"]), dt.timedelta(hours=72))

    def test_healthy(self):
        self.cli.side_effect = [self.search, {"description": "负责产品的设计和研发工作，维护产品后端系统。"}]
        health.run("test")
        data = pb.load("test")
        self.assertFalse(pb.block_state(data, "liepin-search", self.now, "cli")["blocked"])
        self.assertTrue(pb.block_state(data, "猎聘", self.now, "browser")["blocked"])
        self.assertFalse(health.status(data, self.now)["next"])
        health.run("test")
        self.assertEqual(self.cli.call_count, 2)

    def test_off(self):
        with patch.object(pb, "switched_off", return_value={"猎聘"}):
            health.run("test")
        self.cli.assert_not_called()

    def test_bad_detail(self):
        self.cli.side_effect = [self.search, {"description": "请完成安全验证"}]
        health.run("test")
        self.assertTrue(health.status(pb.load("test"), self.now)["next"])

    def test_not_due_and_exact_first_delay(self):
        data = {}
        pb.block(data, "liepin-search", "限流", self.now)
        pb.save("test", data)
        info = health.status(data, self.now)
        self.assertEqual(dt.datetime.fromisoformat(info["next"]), self.now + dt.timedelta(days=1))
        health.run("test")
        self.cli.assert_not_called()

    def test_concurrent_probe_and_new_block(self):
        def new_block(*args):
            self.assertFalse(health.run("test", manual=True)["ok"])
            data = pb.load("test")
            pb.block(data, "liepin-search", "再次限流", self.now)
            pb.save("test", data)
            return self.search
        self.cli.side_effect = new_block
        self.assertFalse(health.run("test")["ok"])
        self.cli.assert_called_once()
        self.assertTrue(health.status(pb.load("test"), self.now)["next"])

    def test_unreadable_budget(self):
        path = pb.path_for("test")
        path.write_text("{", encoding="utf-8")
        self.assertFalse(health.run("test")["ok"])
        self.assertEqual(path.read_text(encoding="utf-8"), "{")
        self.cli.assert_not_called()

    def test_dashboard_button(self):
        import json
        import threading
        import urllib.request
        from http.server import ThreadingHTTPServer
        import serve
        from export_web_data import _block_state

        self.cli.side_effect = [self.search, {"description": "维护和开发后端服务，负责需求分析和设计。"}]
        with patch.object(serve, "active_user", return_value="test"), patch.object(serve, "refresh_if_stale"):
            with ThreadingHTTPServer(("127.0.0.1", 0), serve.Handler) as server:
                thread = threading.Thread(target=server.handle_request)
                thread.start()
                payload = json.dumps({"token": serve.TOKEN, "user": "test"}).encode()
                url = f"http://127.0.0.1:{server.server_port}/api/liepin-health"
                with urllib.request.urlopen(url, data=payload, timeout=5) as response:
                    self.assertTrue(json.load(response)["healthy"])
                thread.join(5)
        panel = _block_state(pb.load("test"), "猎聘")
        self.assertTrue(panel["liepinHealth"]["last"])
        self.assertFalse(panel["liepinHealth"]["next"])
        self.assertEqual([lane["lane"] for lane in panel["blockedLanes"]], ["browser"])
