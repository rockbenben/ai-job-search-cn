import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import submission as sub


class SubmissionTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.enterContext(patch.object(sub, "ROOT", root))
        (root / ".active_user").write_text("test", encoding="utf8")
        self.csv = root / "users/test/job_search_tracker.csv"
        self.path = sub._cli.dashboard_dir("test", root) / "data.json"
        self.path.parent.mkdir(parents=True)
        self.jobs = []
        for i, company in enumerate(["甲公司", "甲公司", "乙公司", "匿名公司"]):
            url = f"https://www.liepin.com/job/{100+i}.shtml"
            self.jobs.append(dict(id=sub.web.stable_id(url, "产品"), url=url, title="产品",
                                  company=company, channel="猎聘", verdict="值得投",
                                  evaluationSaved=True, anonymousEmployer=i == 3, funnels=["materials"]))
        self.save()

    def save(self):
        self.path.write_text(json.dumps(dict(activeUser="test", jobs=self.jobs)), encoding="utf8")

    def call(self, *args):
        return sub.run(sub.parse_args(["--user", "test", *args]))

    def begin(self, *flags, limit=5):
        self.batch = self.call("--begin", "--site", "猎聘", "--limit", str(limit), *flags)["批次"]

    def reserve(self, i, *flags):
        return self.call("--reserve", self.jobs[i]["id"], "--batch", self.batch, *flags)["凭据"]

    def test_history_and_pending(self):
        self.begin()
        token = self.reserve(0, "--account", "abc", "--name", "李明")
        self.assertFalse(self.csv.exists())
        with self.assertRaisesRegex(SystemExit, "待核实"):
            self.reserve(2, "--account", "def")
        self.call("--sent", token)
        self.assertEqual(sub.tracker.load(self.csv)[1][0]["contact_person"], "李明")
        self.begin()
        with self.assertRaisesRegex(SystemExit, "授权范围"):
            self.reserve(1, "--account", "def")
        with self.assertRaisesRegex(SystemExit, "账号重复"):
            self.reserve(2, "--account", "abc")
        with self.assertRaisesRegex(SystemExit, "同名"):
            self.reserve(2, "--name", "李明")
        self.begin("--repeat-company")
        with self.assertRaisesRegex(SystemExit, "账号重复"):
            self.reserve(1, "--account", "abc")
        self.begin("--repeat-contact")
        with self.assertRaisesRegex(SystemExit, "授权范围"):
            self.reserve(1, "--account", "abc")
        self.reserve(2, "--account", "abc")
        self.begin("--repeat-company", "--repeat-contact")
        for i in (0, 2):
            with self.assertRaisesRegex(SystemExit, "授权范围"):
                self.reserve(i, "--account", "abc")

    def test_unknowns_and_limit(self):
        self.begin("--allow-unknown-company", limit=1)
        with self.assertRaisesRegex(SystemExit, "无法识别"):
            self.reserve(3, "--name", "张女士")
        token = self.reserve(3, "--account", "abc")
        self.call("--unsent", token)
        with self.assertRaisesRegex(SystemExit, "上限"):
            self.reserve(2, "--account", "def")
        self.begin("--allow-unknown-contact")
        with self.assertRaisesRegex(SystemExit, "授权范围"):
            self.reserve(3)
        self.reserve(0)

    def test_same_batch_and_new_batch(self):
        self.begin()
        token = self.reserve(0, "--account", "abc")
        self.call("--sent", token)
        with self.assertRaisesRegex(SystemExit, "公司重复"):
            self.reserve(1, "--account", "other")
        with self.assertRaisesRegex(SystemExit, "账号重复"):
            self.reserve(2, "--account", "abc")
        old = self.batch
        self.begin("--repeat-company", "--repeat-contact")
        with self.assertRaisesRegex(SystemExit, "授权范围"):
            self.call("--reserve", self.jobs[2]["id"], "--batch", old, "--account", "abc")

    def test_preview_and_recheck(self):
        self.begin()
        self.jobs[0]["expired"] = True
        self.jobs[1]["url"] += "?next=external"
        self.jobs[2]["verdict"] = "可以考虑"
        self.save()
        data = self.call("--preview", "--site", "猎聘")
        self.assertFalse(data["需到站内核实接收人"])
        self.assertEqual(data["跳过"][0]["原因"], "公司未公开")
        with self.assertRaisesRegex(SystemExit, "可投范围"):
            self.reserve(0, "--account", "abc")
        with self.assertRaisesRegex(SystemExit, "用户已切换"):
            self.call("--preview", "--site", "猎聘", "--user", "another")

    def test_confirm_recovers_after_tracker_saved_before_attempt_saved(self):
        self.begin()
        token = self.reserve(0, "--account", "abc", "--name", "李明")
        write = sub._cli.atomic_write

        def fail_attempt_save(path, content, *args, **kwargs):
            if Path(path).name == "submission_attempts.json":
                raise OSError("simulated interruption")
            return write(path, content, *args, **kwargs)

        with patch.object(sub._cli, "atomic_write", side_effect=fail_attempt_save):
            with self.assertRaisesRegex(OSError, "simulated interruption"):
                self.call("--sent", token)
        original = self.csv.read_bytes()
        self.assertEqual(sub.tracker.load(self.csv)[1][0]["status"], "applied")
        self.assertEqual(self.call("--sent", token), "已记录投递")
        self.assertEqual(self.csv.read_bytes(), original)
        self.assertFalse(self.call("--preview", "--site", "猎聘")["待核实"])

    def test_recovery_does_not_accept_unconfirmed_or_ambiguous_history(self):
        self.begin()
        token = self.reserve(0, "--account", "abc")
        cols = sub.tracker.HEADER
        row = {key: "" for key in cols}
        row.update(source=self.jobs[0]["url"], company=self.jobs[0]["company"], role=self.jobs[0]["title"])
        sub.tracker.save(self.csv, cols, [row])
        with self.assertRaisesRegex(SystemExit, "投递记录已创建"):
            self.call("--sent", token)
        row["status"] = "applied"
        sub.tracker.save(self.csv, cols, [row, row])
        with self.assertRaisesRegex(SystemExit, "投递记录已创建"):
            self.call("--sent", token)
        self.assertIn(token, self.call("--preview", "--site", "猎聘")["待核实"])
