"""Preview the backlog and the real number of missing job descriptions."""
import json
import io
import sys
from tempfile import TemporaryDirectory
from contextlib import redirect_stdout
import unittest
import unittest.mock as mock
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tests"))
import jd_store  # noqa: E402
import prescreen as ps  # noqa: E402
from _srcscan import code_of  # noqa: E402

class TheTwoThingsAreSaidSeparately(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        for module in (jd_store, ps):
            patcher = mock.patch.object(module, "ROOT", root)
            patcher.start()
            self.addCleanup(patcher.stop)
        base = root / "users/u/job_scraper"
        base.mkdir(parents=True)
        self.jobs = {str(i): dict(status="new" if i < 9 else "ranked", title=str(i),
                                  url=f"https://example.org/{i}") for i in range(10)}
        (base / "seen_jobs.json").write_text(json.dumps({"seen": self.jobs}), encoding="utf8")

    def preview(self):
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(ps.main(["--user", "u", "--annual-floor", "30"]), 0)
        self.assertRegex(out.getvalue(), r"9\s*个[^。\n]*读\s*JD")
        self.assertNotRegex(out.getvalue(), r"9\s*个[^。()\n（）]*仍需抓")
        return out.getvalue()

    def test_existing_bodies_reduce_network_cost_but_not_reading_work(self):
        for index, job in enumerate(self.jobs.values()):
            jd_store.save("u", dict(job, description="详情" * 60 if index < 6 or index == 9 else ""))
        with mock.patch.object(jd_store, "status", wraps=jd_store.status) as status:
            result = self.preview()
            status.assert_called_once_with("u")
        self.assertRegex(result, r"3\s*个[^。\n]*抓正文")
        for i in range(6, 9):
            jd_store.save("u", dict(self.jobs[str(i)], description="详情" * 60))
        self.assertRegex(self.preview(), r"0\s*个[^。\n（）]*抓正文")

    def test_unavailable_or_empty_counts_do_not_invent_network_work(self):
        for exc in (SystemExit(), OSError(), None):
            with self.subTest(exc=exc), mock.patch.object(
                    jd_store, "status", side_effect=exc, return_value={"new_total": 0, "new_have": 0}):
                self.assertNotIn("抓正文", self.preview())


class TheStoreSideIsTheOneSource(unittest.TestCase):
    def test_status_still_splits_the_two(self):
        """`status()` 是这两个数的唯一出处。它一旦不再分开算，
        上面那半句就跟着变成猜的。"""
        seg = code_of("tools/jd_store.py", "def status(")
        for k in ("new_total", "new_have"):
            with self.subTest(k=k):
                self.assertIn(k, seg)

    def test_having_a_body_is_what_counts(self):
        """有文件不等于有正文 —— 空壳 detail 不算「已有」。"""
        self.assertFalse(jd_store.has_body(None))
        self.assertFalse(jd_store.has_body({"url": "x"}))
        self.assertFalse(jd_store.has_body({"url": "x", "description": "  "}))
        self.assertTrue(jd_store.has_body(
            {"url": "x", "description": "职位描述" * 40}))


if __name__ == "__main__":
    unittest.main()
