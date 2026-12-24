"""总账区分可投存量、积压时间和未投先下线的材料。"""
from __future__ import annotations

import importlib
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
doctor = importlib.import_module("doctor")

AUTO = (ROOT / "workflows" / "job-auto.md").read_text(encoding="utf-8")


class BacklogReport(unittest.TestCase):
    def setUp(self):
        from datetime import date
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.user = Path(tmp.name)
        self.snap = self.user / "job_scraper/dashboard/data.json"
        self.snap.parent.mkdir(parents=True)
        self.today = date(2030, 1, 31)

    def save(self, *jobs, owner=None):
        import json
        self.snap.write_text(json.dumps({"activeUser": owner or self.user.name, "jobs": jobs}),
                             encoding="utf-8")

    def test_wrap_up_gets_backlog_from_doctor(self):
        import re
        commands = re.findall(r"(?m)^\s*python\s+tools/(\w+)\.py", AUTO)
        self.assertLess(commands.index("serve"), commands.index("doctor"))
        section, = [s for s in re.split(r"(?m)^#{1,3}\s+", AUTO)
                    if re.search(r"(?m)^python\s+tools/doctor\.py\s*$", s)]
        demand = "\n".join(line for line in section.splitlines()[1:] if not line.lstrip().startswith(">"))
        for field in ("备好|待投|就绪", "最久|时长|多久|天数", "下线|失效|过期"):
            self.assertRegex(demand, field)

    def test_lost_is_separate_from_ready_and_already_sent(self):
        row = dict(materials={"chat": "材料"})
        self.save(row, dict(row, expired=True), dict(row, applied=True, expired=True),
                  dict(row, dupOf="a", expired=True), dict(row, skipped=True), dict(row, verdict="跳过"))
        age = doctor.ready_age(self.user, self.today)
        self.assertEqual((age["n"], age["lost"]), (1, 1))

    def test_age_is_from_materials_not_listing(self):
        self.save(dict(materials={"generatedOn": "2030-01-20"}, queuedLong=True),
                  dict(materials={"generatedOn": "2030-01-30"}),
                  dict(materials={"chat": "没有日期"}), dict(materials={"generatedOn": "2031-01-01"}))
        self.assertEqual(doctor.ready_age(self.user, self.today),
                         dict(n=4, old=1, lost=0, dated=2, median=6))

    def test_foreign_snapshot_cannot_supply_counts(self):
        self.save(dict(materials={"chat": "x"}, queuedLong=True), owner="other")
        self.assertEqual(doctor.ready_age(self.user, self.today), {})
        self.assertEqual(doctor.ready_note(self.user, self.today), "")

    def test_loss_is_reported_even_without_old_jobs(self):
        row = dict(materials={"chat": "x"})
        self.save(row, row, dict(row, expired=True))
        note = doctor.ready_note(self.user, self.today)
        self.assertRegex(note, r"2\s*个")
        self.assertRegex(note, r"1\s*个[^。]*下线")

    def test_no_warning_until_a_job_gets_old_or_expires(self):
        row = dict(materials={"chat": "x"})
        self.save(row)
        self.assertEqual(doctor.ready_note(self.user, self.today), "")
        self.save(dict(row, queuedLong=True))
        self.assertTrue(doctor.ready_note(self.user, self.today))

    def test_backlog_does_not_stop_materials(self):
        import auto_progress as auto
        state = auto.progress([dict(id="old", verdict="值得投", queuedLong=True,
                                    materials={"chat": "x"}, outreachFields=["chat"], evaluationSaved=True),
                               dict(id="new", verdict="强匹配")])
        plan = auto.next_step(state, auto.round_progress([], {}, []), materials=True)
        self.assertEqual((plan["action"], plan["batch"]), ("prepare", ["new"]))

class TheNumbersItAsksForReallyExist(unittest.TestCase):
    """**现拿代码来对。** 要求报三个数，而那三个数得真的算得出来。"""

    def test_ready_age_returns_all_three_keys(self):
        a = doctor.ready_age(ROOT / "users" / _active())
        if not a:
            self.skipTest("没有面板快照 —— 那时它按约定返回 {}，不猜")
        for k in ("n", "old", "lost", "median"):
            with self.subTest(k=k):
                self.assertIn(k, a)

    def test_ready_note_says_nothing_when_there_is_nothing_to_say(self):
        """一个都没过期、也没排超过两周 → 空串，这一行不占地方。"""
        with tempfile.TemporaryDirectory() as td:
            self.assertEqual(doctor.ready_note(Path(td)), "",
                             "没有快照时也该闭嘴，而不是编一句")

    def test_the_two_referenced_names_are_real(self):
        """引一条不存在的东西，这个仓库栽过一次（规则真、出处假）。"""
        self.assertTrue(hasattr(doctor, "ready_age"))
        self.assertTrue(hasattr(doctor, "ready_note"))
        bd = importlib.import_module("build_dashboard")
        self.assertTrue(hasattr(bd, "season_note"))


class ItIsNotZeroByAccident(unittest.TestCase):
    """现算：这一行对活动用户此刻的数据真的有话说。"""

    def test_the_live_note_carries_the_loss(self):
        udir = ROOT / "users" / _active()
        if not udir.is_dir():
            self.skipTest("没有活动用户")
        a = doctor.ready_age(udir)
        if not a or not a.get("n"):
            self.skipTest("手上没有备好没发的材料 —— 好事")
        note = doctor.ready_note(udir)
        if not a.get("lost") and not a.get("old"):
            self.assertEqual(note, "", "没什么可说时却说了话")
            self.skipTest("既没过期也没排太久")
        self.assertTrue(note, "有话说却返回了空串")
        self.assertIn(str(a["n"]), note)
        if a.get("lost"):
            self.assertIn("白做", note,
                          "有材料因为岗位下线而白做，那句话却没提")


def _active() -> str:
    p = ROOT / ".active_user"
    return p.read_text(encoding="utf-8").strip() if p.is_file() else ""


if __name__ == "__main__":
    unittest.main()
