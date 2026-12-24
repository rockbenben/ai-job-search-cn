"""平台状态由风控决定。用户开关只影响本轮名单和状态注脚。"""
import datetime as dt
import io
import re
from contextlib import redirect_stdout
from unittest.mock import patch
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tests"))
import export_web_data as X  # noqa: E402
import portal_budget as pb  # noqa: E402
from _srcscan import code_of  # noqa: E402


class TheSwitchIsReadTheSameWay(unittest.TestCase):
    def _write(self, root, obj):
        d = root / "users" / "u" / "job_scraper"
        d.mkdir(parents=True)
        if obj is not None:
            (d / "portals.json").write_text(json.dumps(obj, ensure_ascii=False),
                                            encoding="utf-8")

    def test_missing_file_means_all_on(self):
        """**缺文件 ≠ 全关。** 抄漏这条，第一次跑就说四家全关。"""
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._write(root, None)
            import unittest.mock as mock
            with mock.patch.object(pb, "ROOT", root):
                self.assertEqual(pb.switched_off("u"), set())

    def test_a_broken_file_means_all_on_too(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "users" / "u" / "job_scraper").mkdir(parents=True)
            (root / "users" / "u" / "job_scraper" / "portals.json").write_text(
                "{ 坏了", encoding="utf-8")
            import unittest.mock as mock
            with mock.patch.object(pb, "ROOT", root):
                self.assertEqual(pb.switched_off("u"), set())

    def test_a_false_value_counts_as_off(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._write(root, {"猎聘": False, "BOSS": True, "智联": True})
            import unittest.mock as mock
            with mock.patch.object(pb, "ROOT", root):
                self.assertEqual(pb.switched_off("u"), {"猎聘"})

    def test_a_null_value_counts_as_off(self):
        """正本是 `bool(d.get(k, True))` —— 手改过的文件里 `null` 算关。
        写成 `v is False` 的话两处当场说反。"""
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._write(root, {"猎聘": None, "BOSS": True})
            import unittest.mock as mock
            with mock.patch.object(pb, "ROOT", root):
                self.assertEqual(pb.switched_off("u"), {"猎聘"})

    def test_it_agrees_with_the_exporter(self):
        """两份判据同源。分叉了，面板和这份报告就会说反。
        **值域要扫全**：只拿 True/False 比，`null` 那一格的分叉照样漏。"""
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._write(root, {"猎聘": False, "BOSS": True,
                               "智联": None, "前程无忧": 0})
            import unittest.mock as mock
            with mock.patch.object(pb, "ROOT", root), \
                 mock.patch.object(X, "ROOT", root):
                mine = pb.switched_off("u")
                theirs = {k for k, v in X.portals_enabled("u").items() if not v}
            self.assertEqual(mine, theirs)


class TheVerdictStaysAboutThePlatform(unittest.TestCase):
    """**不许把两道门合并。** 合并之后没人解释得清是哪一层挡的。"""

    def test_footnote_appends_to_the_matching_platform_only(self):
        now = dt.datetime(2026, 8, 23, 10)
        normal = pb.status_lines({}, now)
        for line in normal:
            self.assertNotIn("←", line)
            self.assertNotRegex(line, r"关掉|未勾选|已关闭")
        for site in pb.HOME:
            with self.subTest(site=site):
                disabled = pb.status_lines({}, now, {site})
                changes = [(a, b) for a, b in zip(normal, disabled, strict=True) if a != b]
                (old, new), = changes
                self.assertEqual(old.split()[0], site)
                self.assertRegex(old.split()[1], r"^(?:可以抓|可用|可抓取)$")
                prefix, note = re.split(r"\s+←\s*", new)
                self.assertEqual(prefix, old.rstrip())
                self.assertRegex(note, r"(?:总览|面板|用户|你).*(?:关掉|关闭|未勾选)")

    def test_switch_and_platform_hold_vary_independently(self):
        now = dt.datetime(2026, 8, 23, 10)
        with tempfile.TemporaryDirectory() as tmp, patch.object(pb, "ROOT", Path(tmp)):
            path = Path(tmp) / "users/u/job_scraper/portals.json"
            path.parent.mkdir(parents=True)
            for enabled in (False, True):
                for held in (False, True):
                    with self.subTest(enabled=enabled, held=held):
                        config = json.dumps({"BOSS": enabled})
                        path.write_text(config, encoding="utf-8")
                        data = {}
                        if held:
                            pb.block(data, "boss-browser", "验证", now)
                        self.assertEqual(pb.check(data, "boss-browser", now)[0], not held)
                        plan = {lane: ok for ok, lane, _ in pb.round_plan(data, "u", now)}
                        self.assertEqual(plan.get("boss-browser"), (not held) if enabled else None)
                        self.assertTrue(plan["liepin-search"])
                        with patch.object(pb, "load_stamped", return_value=(data, None)):
                            output = io.StringIO()
                            with redirect_stdout(output):
                                self.assertEqual(pb.main(["--user", "u"]), 0)
                            row, = [s for s in output.getvalue().splitlines()
                                    if s.strip().startswith("BOSS")]
                            self.assertEqual("←" in row, not enabled)
                            with redirect_stdout(io.StringIO()):
                                code = pb.main(["--user", "u", "--check", "boss-browser"])
                            self.assertEqual(code, int(held))
                        self.assertEqual(path.read_text(encoding="utf-8"), config)


class TheSeparationIsStillWrittenDown(unittest.TestCase):
    @staticmethod
    def owners(text):
        for para in text.replace("*", "").split("\n\n"):
            if "portals.json" not in para:
                continue
            if (re.search(r"用户[^，。\n]*(?:选择|决定|勾选|开关|想不想抓)", para)
                    and re.search(r"平台[^，。\n]*(?:限制|风控|限流|放行|让不让抓)|(?:限流|风控)[^，。\n]*平台", para)):
                return True
        return False

    def test_the_workflow_still_explains_the_two_owners(self):
        text = (ROOT / "workflows/job-scrape.md").read_text(encoding="utf-8")
        self.assertTrue(self.owners(text))
        self.assertTrue(self.owners("portals.json 保存用户选择，平台决定是否放行。"))
        self.assertFalse(self.owners("portals.json 保存平台选择，用户决定是否放行。"))
        self.assertFalse(self.owners("portals.json 保存用户选择。"))

    def test_the_check_api_is_untouched(self):
        """`--check` 的退出码是 `/job-scrape` 的闸门。**只扫代码** ——
        `switched_off` 的 docstring 里正引着「portals.json」那几个字。"""
        seg = code_of("tools/portal_budget.py", "def check(")
        self.assertNotIn("portals.json", seg, "闸门 API 开始读用户开关了")
        self.assertNotIn("switched_off", seg)


if __name__ == "__main__":
    unittest.main()
