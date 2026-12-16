import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from datetime import date
import application_report as app


class Report(unittest.TestCase):
    def row(self, status, **kw):
        return dict(status=status, date=date.today().isoformat(), **kw)

    def test_rates_and_funnel(self):
        rows = [self.row(s) for s in ("applied", "interview", "offer", "hired", "interview_only", "no_response")]
        data = app.summary(rows)
        self.assertEqual(list(data["funnel"].values()), [6, 3, 2, 1])
        self.assertEqual(data["closed"], 67)
        self.assertEqual(data["pass"], 50)
        self.assertEqual(sum(data["states"].values()), 6)
        self.assertIsNone(app.summary(rows[:1])["pass"])
        self.assertIsNone(app.summary(rows[:3])["closed"])
        self.assertEqual(app.summary([self.row("no response")])["pass"], 0)

    def test_offline_markup_escapes_all_values(self):
        attack = '"><script>alert(1)</script>'
        row = self.row("applied", company=attack, notes=attack * 10, sector=attack, source="javascript:x")
        html, _ = app.render([row], {}, date.today())
        for unsafe in (attack, 'src="http', 'href="javascript:', "回复率 0%"):
            self.assertNotIn(unsafe, html)
        self.assertIn("&lt;script&gt;", html)
        self.assertIn("还不够下结论", html)
        self.assertEqual(html.count('role="img"'), 6)
        self.assertIn("还没有", html)
        self.assertIn("row.hidden", html)

    def test_archive_only_supplements_the_table(self):
        with tempfile.TemporaryDirectory() as d:
            base = Path(d).resolve()
            for name in ("甲", "乙"):
                (base / name).mkdir()
                (base / name / "job-outcome.md").write_text(
                    f"# 投递结果：{name} — 设计\n**状态：** rejected\n## 走到了哪几关\n"
                    "- [x] HR 初面\n- [ ] 终面\n## 记录\n<测试>\n", encoding="utf8")
            row = self.row("rejected", company="甲", role="设计")
            html, data = app.render([row], {}, date.today(), base)
            self.assertIn("HR 初面", html)
            self.assertIn("乙 · HR 初面", html)
            self.assertNotIn("终面", html)
            self.assertNotIn("<测试>", html)
            self.assertEqual(data["total"], 1)
            self.assertNotIn("notes", row)

    def test_empty_and_unknown(self):
        with self.assertRaises(ValueError):
            app.render([], {}, date.today())
        with self.assertRaises(ValueError):
            app.render([self.row("unknown")], {}, date.today())

    def test_cli_no_output_for_empty_and_explicit_path(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d).resolve()
            base = root / "users/demo"
            base.mkdir(parents=True)
            out = root / "result.html"
            with patch.object(app, "ROOT", root), patch.object(app.webbrowser, "open", return_value=True) as opened:
                args = ["--user", "demo", "--open", str(out)]
                app.main(args)
                self.assertFalse(out.exists())
                opened.assert_not_called()
                path = base / "job_search_tracker.csv"
                path.write_bytes(b"status,date,company,role\napplied,2020-01-01,a,b\n")
                app.main(args)
                self.assertTrue(out.exists())
                opened.assert_called_once_with(out.as_uri())
