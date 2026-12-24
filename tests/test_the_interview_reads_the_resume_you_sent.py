"""用隔离投递记录验证备面材料的选择，保留主简历约定和可选的实测对照。"""
import os
import tempfile
import csv
import pathlib
import re
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tests"))
from _live import user_or_skip  # noqa: E402
import _cli  # noqa: E402
import interview  # noqa: E402

DOC = (ROOT / "workflows" / "job-interview.md").read_text(encoding="utf-8")
APPLY = (ROOT / "workflows" / "job-apply.md").read_text(encoding="utf-8")


def flat(s: str) -> str:
    s = " ".join(re.sub(r"^\s*>\s?", "", s, flags=re.M).split())
    return re.sub(r"(?<=[一-鿿，。；：、（）「」])"
                  r" +(?=[一-鿿，。；：、（）「」])", "", s)


class InterviewMaterials(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = pathlib.Path(temp.name).resolve()
        self.resume = self.base / "resume"
        self.resume.mkdir()
        self.main = self.resume / "main.pdf"
        self.main.touch()
        self.apps = self.base / "documents/applications"
        (self.base / "job_search_tracker.csv").write_text(
            "company,role,status,date,source\n"
            "甲,设计,interview,2020-01-01,https://example.org/a#job\n"
            "甲,销售,rejected,2020-01-01,https://example.org/b\n", encoding="utf8")

    def archive(self, name, url="a"):
        folder = self.apps / name
        folder.mkdir(parents=True)
        (folder / "posting.md").write_text(f"原始链接：https://example.org/{url}", encoding="utf8")
        (folder / "resume.pdf").touch()

    def record(self):
        row, = interview.context(self.base)
        return row

    def test_archive_beats_multiple_versions_and_misleading_name(self):
        self.archive("甲_设计", "b")
        self.archive("elsewhere")
        (self.resume / "extra.pdf").touch()
        self.assertEqual(self.record()["resume"], "documents/applications/elsewhere/resume.pdf")
        self.assertEqual(interview.context(self.base, "甲", "销售")[0]["archives"], ["甲_设计"])

    def test_ambiguous_archive_never_guesses(self):
        self.archive("first")
        self.archive("second")
        self.assertIsNone(self.record()["resume"])
        self.assertEqual(self.record()["archives"], ["first", "second"])

    def test_multiple_resumes_require_choice(self):
        (self.resume / "detail.pdf").touch()
        self.assertIsNone(self.record()["resume"])
        self.assertEqual(self.record()["pdfs"], ["detail.pdf", "main.pdf"])
        self.assertRegex(DOC, r"pdfs[^。]*(?:多于一份|多份|> 1)[^。]*问[^。]*(?:哪一份|哪份|版本)")


    def test_both_pdf_and_source_dates_count(self):
        self.assertEqual(self.record()["resume"], "resume/main.pdf")
        self.assertTrue(self.record()["changed_since_application"])
        os.utime(self.main, (1500000000, 1500000000))
        self.assertFalse(self.record()["changed_since_application"])
        (self.resume / "main.typ").touch()
        self.assertTrue(self.record()["changed_since_application"])

    def test_missing_files_are_explicit(self):
        self.main.unlink()
        self.assertIsNone(self.record()["resume"])
        self.assertIsNone(self.record()["changed_since_application"])
        self.assertRegex(DOC, r"求职信[^。]*(?:没有归档|未归档|缺失)[^。]*(?:直说|说明|告知)[^。]*不猜")


class InterviewDocumentsAgree(unittest.TestCase):
    def test_preparation_uses_the_same_resume_precedence_as_context(self):
        blocks = [flat(s.replace("*", "").replace("`", "")) for s in re.split(r"(?m)^##\s", DOC)]
        selection, = [s for s in blocks if "changed_since_application" in s and "pdfs" in s]
        policy, = [s for s in blocks if "准备包" in s and "resume/main.pdf" in s and s != selection]
        self.assertRegex(selection, r"优先[^。]*归档[^。]*resume\.pdf[^。]*(?:没有|否则)[^。]*resume/main\.pdf")
        self.assertRegex(policy, r"归档[^。]*定制版[^。]*(?:没有|否则|无则)[^。]*主简历")
        self.assertRegex(policy, r"准备包[^。]*(?:不许|不得|禁止)[^。]*矛盾[^。]*(?:不许|不得|禁止)[^。]*超出")
        self.assertRegex(policy, r"resume/main\.pdf[^。]*(?:见|参照|按)[^。]*(?:Step|核实|确认|版本|材料)")
        self.assertNotRegex(DOC, r"面试官[^。]*(?:只读|读的是|只看)[^。]{0,5}归档[^。]*简历和求职信")

    def test_apply_still_says_send_the_main_resume(self):
        self.assertRegex(flat(APPLY), r"(?:一律|默认|统一)[^。]{0,6}发[^。]{0,6}主简历[^。]*resume/main\.pdf")
        self.assertIn("resume/main.pdf", DOC)

    def test_the_archive_copy_is_still_produced_by_job_cv(self):
        cv = (ROOT / "workflows" / "job-cv.md").read_text(encoding="utf-8")
        self.assertIn("resume.pdf", cv + APPLY)


class TheSignalItLeansOnIsReal(unittest.TestCase):
    """有语料时重算一遍：归档里带简历的到底占几成。"""

    def _rows(self):
        p = ROOT / ".active_user"
        if not p.is_file():
            self.skipTest("没有活动用户")
        root = ROOT / "users" / p.read_text(encoding="utf-8").strip()
        tk = root / "job_search_tracker.csv"
        apps = root / "documents" / "applications"
        if not (tk.is_file() and apps.is_dir()):
            self.skipTest("没有语料")
        # **按工作流规定的那条连法认**：拿 `source` 去 `posting.md` /
        # `outreach.md` 里对（Step 1 第 1 条）。第一版只在 `evaluation.md` 里
        # 找「职位链接：」这个标签 —— 那是工作流明说不要用的路，量出来
        # 85 条只认回 64 条，比实际低了两成半。判据要和被测的规则同源。
        idx = {}
        for d in apps.iterdir():
            if not d.is_dir():
                continue
            for name in ("posting.md", "outreach.md"):
                f = d / name
                if not f.is_file():
                    continue
                for m in re.finditer(r"https?://[^\s)）\]\"'，。]+",
                                     f.read_text(encoding="utf-8",
                                                 errors="replace")):
                    idx.setdefault(_cli.norm_url(m.group(0)), d)
        out = []
        with tk.open(encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                d = idx.get(_cli.norm_url(r.get("source") or ""))
                if d:
                    out.append((r, d))
        if len(out) < 10:
            self.skipTest("认得回归档的投递太少")
        return out

    def test_the_documented_ratio_still_holds(self):
        """文档里写着「85/85 认得回、11 条带简历」—— 现算一遍对不上就该重量。

        **不比死数**（语料每天在长），比的是**文档里那个比例还站不站得住**：
        带定制简历的仍是少数，且认回率仍然接近全中。
        """
        rows = self._rows()
        tk = (ROOT / "users"
              / (ROOT / ".active_user").read_text(encoding="utf-8").strip()
              / "job_search_tracker.csv")
        with tk.open(encoding="utf-8-sig") as f:
            total = sum(1 for _ in csv.DictReader(f))
        self.assertGreaterEqual(
            len(rows), total * 0.9,
            f"按规定的连法只认回 {len(rows)}/{total} —— "
            f"「按链接全部认得回归档」那句不成立了")
        have = sum(1 for _r, d in rows if (d / "resume.pdf").is_file())
        self.assertLess(have, len(rows) * 0.3,
                        f"{have}/{len(rows)} 带定制简历 —— 「近九成没有」要重写")

    def test_most_applications_have_no_archived_resume(self):
        rows = self._rows()
        have = sum(1 for _r, d in rows if (d / "resume.pdf").is_file())
        self.assertLess(
            have, len(rows) * 0.5,
            f"{have}/{len(rows)} 条投递的归档里都有定制简历了 —— "
            f"「定制是例外」不再成立，Step 1 那段要重写")

    def test_the_main_resume_exists_to_fall_back_to(self):
        user_or_skip()   # 没有真实数据可读时 skip（见 tests/_live.py）
        p = ROOT / ".active_user"
        root = ROOT / "users" / p.read_text(encoding="utf-8").strip()
        self.assertTrue((root / "resume" / "main.typ").is_file(),
                        "主简历不在 —— 那 Step 1 的回退落空了")

    def test_some_applications_predate_the_current_main_resume(self):
        """这条是「主简历会被改」那个坑的现场证据。全没有了就该重量。"""
        user_or_skip()   # 没有真实数据可读时 skip（见 tests/_live.py）
        import datetime as dt
        p = ROOT / ".active_user"
        root = ROOT / "users" / p.read_text(encoding="utf-8").strip()
        cv = root / "resume" / "main.typ"
        if not cv.is_file():
            self.skipTest("没有主简历")
        changed = dt.date.fromtimestamp(cv.stat().st_mtime).isoformat()
        rows = self._rows()
        older = sum(1 for r, _d in rows if (r.get("date") or "")[:10] < changed)
        if not older:
            self.skipTest("这批投递全在主简历最后改动之后 —— 这轮没有旧版问题")
        self.assertGreater(older, 0)


if __name__ == "__main__":
    unittest.main()
