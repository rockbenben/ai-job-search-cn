"""Only a CLI hold transfers CLI jobs to the browser queue."""
import io
from contextlib import redirect_stdout
from unittest import mock
import datetime as dt
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tests"))
import fetch_details as fd  # noqa: E402
import portal_budget as pb  # noqa: E402
from _srcscan import code_of  # noqa: E402


class WhoOwnsTheCliBatch(unittest.TestCase):
    """用假的 `_missing_alive` 与假的闸门跑，不碰真库。"""

    def setUp(self):
        self.rows = {
            fd.CLI_PORTAL: [{"url": "u1", "title": "猎聘岗", "first_seen": "2026-08-27"}],
            "boss-browser": [{"url": "u2", "title": "BOSS岗", "first_seen": "2026-08-20"}],
        }
        self._alive, self._state, self._load = (
            fd._missing_alive, pb.block_state, pb.load)
        fd._missing_alive = lambda user: dict(self.rows)
        pb.load = lambda user: {}

    def tearDown(self):
        fd._missing_alive, pb.block_state, pb.load = (
            self._alive, self._state, self._load)

    def _todo(self, blocked_lane=None):
        def fake(data, portal, now, lane=""):
            hit = blocked_lane is not None and lane == blocked_lane
            return {"blocked": hit, "why": "", "held_minutes": 0,
                    "where": "", "lane": lane}
        pb.block_state = fake
        return [e["title"] for e in fd.browser_todo("u")]

    def test_normally_the_cli_batch_stays_out(self):
        self.assertEqual(self._todo(), ["BOSS岗"])

    def test_when_the_cli_lane_is_blocked_its_batch_joins(self):
        self.assertEqual(sorted(self._todo("cli")), ["BOSS岗", "猎聘岗"])

    def test_a_blocked_browser_lane_does_not_pull_it_in(self):
        """浏览器自己封着时把猎聘那批塞进浏览器名单 —— 正好反了。"""
        self.assertEqual(self._todo("browser"), ["BOSS岗"])


class ItAsksTheGateRatherThanGuessing(unittest.TestCase):
    SEG = code_of("tools/fetch_details.py", "def browser_todo(", "def missing_urls(")

    def test_the_lane_is_named(self):
        self.assertIn('lane="cli"', self.SEG,
                      "省了 lane 就变成「有没有任何一条通道被封」，口径反了")

    def test_it_does_not_reimplement_the_gate(self):
        for w in ("blocked_until", "isoformat", "timedelta"):
            self.assertNotIn(w, self.SEG, f"又在这里自己解析冷却（{w}）")

    def test_real_gate_redirects_the_whole_batch(self):
        count = fd.DEFAULT_LIMIT * 2 + 1
        rows = [dict(url=f"u{i}", title=str(i), portal=fd.CLI_PORTAL) for i in range(count)]
        budget = {}
        with (mock.patch.object(fd, "_missing_alive", return_value={fd.CLI_PORTAL: rows}),
              mock.patch.object(pb, "load", return_value=budget)):
            self.assertFalse(fd.browser_todo("u"))
            pb.block(budget, fd.CLI_PORTAL, "RATE_LIMITED", dt.datetime.now())
            self.assertCountEqual([r["url"] for r in fd.browser_todo("u")],
                                  [r["url"] for r in rows])


class TheMessageThatPointsHereStillPointsHere(unittest.TestCase):
    def test_the_stop_message_still_sends_people_to_this_list(self):
        result = dict(ok=0, failed=[], stopped="RATE_LIMITED")
        output = io.StringIO()
        with (mock.patch.object(fd._cli, "pick_user", return_value="u"),
              mock.patch.object(fd, "missing_urls", return_value=[dict(url="u")]),
              mock.patch.object(fd, "missing_by_portal", return_value={}),
              mock.patch.object(fd, "run", return_value=result) as run, redirect_stdout(output)):
            self.assertEqual(fd.main(["--missing", "--apply"]), 0)
            run.assert_called_once()
        self.assertIn("python tools/fetch_details.py --browser-list", output.getvalue())
        self.assertIn("python tools/liepin_health.py", output.getvalue())


if __name__ == "__main__":
    unittest.main()
