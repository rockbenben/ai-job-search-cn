"""薪资字段、年包预筛和平台筛选的单位与用途。"""
import json
import pathlib
import re
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

TPL = (ROOT / "profile.example" / "candidate.md").read_text(encoding="utf-8")
SETUP = (ROOT / "workflows" / "job-setup.md").read_text(encoding="utf-8")
RESUME = (ROOT / "workflows" / "job-resume.md").read_text(encoding="utf-8")


def flat(s: str) -> str:
    s = " ".join(s.split())
    return re.sub(r"(?<=[一-鿿，。；：、（）「」])"
                  r" +(?=[一-鿿，。；：、（）「」])", "", s)


def tpl_salary() -> str:
    section, = [s for s in re.split(r"(?m)^## ", TPL) if "[YOUR_SALARY_FLOOR]" in s]
    return section


UNIT = r"月薪\s*[×x*]\s*薪数"
FIELDS = ("CURRENT_COMP", "SALARY_EXPECTATION", "SALARY_FLOOR", "SALARY_FLOOR_NEGOTIABLE")


def salary_questions(text):
    groups = re.split(r"(?m)^(?:\*\*问[：:]|#{2,4}\s+)", text)
    questions = {}
    for name in FIELDS:
        block, = [b for b in groups if f"[YOUR_{name}]" in b]
        questions[name] = block
    return questions


class SalaryContracts(unittest.TestCase):
    def test_template_and_setup_agree_on_four_distinct_fields(self):
        section = tpl_salary()
        questions = salary_questions(SETUP)
        self.assertEqual(len(set(questions.values())), len(FIELDS))
        for token in re.findall(r"\[YOUR_[A-Z_]+\]", section):
            self.assertIn(token, SETUP)
        for name, body in questions.items():
            with self.subTest(field=name):
                row, = [line for line in section.splitlines() if f"[YOUR_{name}]" in line]
                self.assertRegex(body, r"(?m)^> .*?[？?]")
                if name == FIELDS[-1]:
                    self.assertRegex(section, r"(?m)^- .*?\[YOUR_SALARY_FLOOR\].*\n  - .*?\[YOUR_SALARY_FLOOR_NEGOTIABLE\]")
                    for source in (row, body):
                        self.assertRegex(source, r"(?:没有|无|不能).{0,12}不松")
                else:
                    self.assertRegex(row, UNIT)
                    self.assertRegex(body.split("写入")[0], UNIT)

    def test_each_question_must_have_its_own_destination(self):
        with self.assertRaises(ValueError):
            salary_questions(SETUP.replace("[YOUR_SALARY_FLOOR]", "[YOUR_CURRENT_COMP]"))

    def test_floor_is_recorded_in_both_units_and_not_disclosed(self):
        row, = [s for s in tpl_salary().splitlines() if "[YOUR_SALARY_FLOOR]" in s]
        q = salary_questions(SETUP)["SALARY_FLOOR"]
        for line in (row, flat(q).split("[YOUR_SALARY_FLOOR]")[1]):
            self.assertRegex(line, UNIT + r"[^。]*年包")
            self.assertRegex(line, r"两个数都写|两者都写|同时记录|均须记录")
        self.assertRegex(q, r"(?:不会|不向|不主动|禁止)[^。]*(?:对方|雇主|披露|公开)")
        self.assertIn("workflows/job-resume.md", q)

    def test_prescreen_keeps_the_same_monthly_offer_when_extra_months_clear_the_floor(self):
        import prescreen
        for months in (12, 13, 14, 15, 16):
            with self.subTest(months=months):
                job = {"salary": f"18-20k·{months}薪"}
                self.assertEqual(prescreen.annual_high_wan(job), (2 * months, False))
                self.assertEqual(prescreen.rule_annual(job, 28) is None, months >= 14)
        self.assertEqual(prescreen.annual_high_wan({"salary": "面议"}), (None, False))

    def test_template_has_no_personal_salary_range(self):
        self.assertNotRegex(tpl_salary(), r"(?i)\d+\s*[k万]?\s*[-~至]\s*\d+\s*[k万]")

    def test_negotiable_search_value_and_rejection_floor_have_separate_consumers(self):
        q = salary_questions(SETUP)[FIELDS[-1]]
        for source in (flat(q), flat(tpl_salary())):
            self.assertRegex(source, r"底线[^。]{0,16}(?:淘汰|排除|预筛)")
            self.assertRegex(source, r"tools/prescreen\.py\s*--annual-floor")
            self.assertRegex(source, r"(?:可谈|能松)[^。]{0,28}(?:筛选框|平台)")
        self.assertIn("workflows/job-resume.md", tpl_salary())
        self.assertRegex(flat(q), r"填低[^。]*(?:招呼|消息|联系).*填高[^。]*(?:看不见|遗漏|漏掉)")

    def test_resume_checklist_matches_platform_units_and_warns_of_both_risks(self):
        row, = [s for s in RESUME.splitlines() if re.match(r"\|\s*\**期望薪资\**\s*\|", s)]
        self.assertRegex(row, r"(?:先|核对)[^。]*月薪[^。]*年薪")
        self.assertRegex(row, r"(?:不要|禁止|不可|不得)[^。]*年包\s*[÷/]\s*12")
        self.assertRegex(row, r"按可谈[^。]*(?:不按|而非)[^。]*理想")
        self.assertRegex(row, r"填低[^。]*(?:压|议价)")
        self.assertRegex(row, r"填高[^。]*(?:静默|漏|少掉)")
        self.assertIn("可谈到", row)
        self.assertIn("profile.example/candidate.md", row)
        self.assertRegex(RESUME, r"(?:不要|不得|禁止)[^。]{0,8}(?:动|更改|修改)[^。]{0,6}设置")

    def test_platform_checklist_keeps_salary_separate_from_location_and_role(self):
        table, = [s for s in re.findall(r"(?m)(?:^\|.*\|\s*$\n?)+", RESUME)
                  if "**期望薪资**" in s]
        labels = [line.split("|")[1].strip(" *") for line in table.splitlines() if "|" in line]
        for pattern in ("期望薪资", "期望岗位.*期望城市", "最近刷新/活跃时间", "简历公开范围",
                        "求职状态", "简历完整度", "屏蔽现任公司", "在线简历.*PDF"):
            self.assertEqual(sum(bool(re.search(pattern, label)) for label in labels), 1, pattern)


class TheSignalItLeansOnIsReal(unittest.TestCase):
    def _seen(self):
        p = ROOT / ".active_user"
        if not p.is_file():
            self.skipTest("没有活动用户")
        u = p.read_text(encoding="utf-8").strip()
        f = ROOT / "users" / u / "job_scraper" / "seen_jobs.json"
        if not f.is_file():
            self.skipTest("没有职位库")
        return json.loads(f.read_text(encoding="utf-8"))["seen"]

    @staticmethod
    def _hi_month(s: str):
        s = (s or "").replace("K", "k")
        if "万" in s or "w" in s.lower():
            v = [float(x) for x in re.findall(r"(\d+(?:\.\d+)?)\s*(?=[万wW])", s)]
            return max(v) * 10 if v else None
        v = [float(x) for x in re.findall(r"(\d+(?:\.\d+)?)\s*k", s)]
        return max(v) if v else None

    def _band(self, lo: float, hi: float, floor_wan: float):
        n = 0
        for e in self._seen().values():
            if not isinstance(e, dict):
                continue
            s = e.get("salary") or ""
            if not re.search(r"\d", s):
                continue
            m = self._hi_month(s)
            if not m or m > 300:
                continue
            mm = e.get("salaryMonths")
            g = re.search(r"(\d{2})薪", s)
            months = mm if isinstance(mm, (int, float)) and mm else (
                int(g.group(1)) if g else 16)
            if m * months / 10 >= floor_wan and lo <= m < hi:
                n += 1
        return n

    def test_the_band_between_the_two_numbers_is_not_empty(self):
        """底线 42 万：按 15 薪折是 28k，按 12 个月折是 35k。"""
        n = self._band(28.0, 37.5, 42.0)
        self.assertGreater(n, 50,
                           f"两个数之间只有 {n} 个岗 —— 这条规则的依据变弱了，"
                           f"重新量一次")

    def test_the_months_really_vary(self):
        """薪数要是都一样，月薪和年包就能互换，整条规则不成立。"""
        got = set()
        for e in self._seen().values():
            if not isinstance(e, dict):
                continue
            g = re.search(r"(\d{2})薪", e.get("salary") or "")
            if g:
                got.add(int(g.group(1)))
        self.assertGreater(len(got), 3, f"薪数只见到 {sorted(got)}")


if __name__ == "__main__":
    unittest.main()
