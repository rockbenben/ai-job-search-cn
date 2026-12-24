"""从搜索卡片到联系记录只保存姓氏，不能用角色替代姓名。"""
import csv
import json
import pathlib
import re
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tests"))
from _live import user_or_skip  # noqa: E402
import audit_pipeline as ap  # noqa: E402
import _cli  # noqa: E402

CLI = ROOT / ".agents" / "skills" / "liepin-search"
HELPERS = (CLI / "cli" / "src" / "helpers.ts").read_text(encoding="utf-8")
SKILL = (CLI / "SKILL.md").read_text(encoding="utf-8")
URLREF = (CLI / "url-reference.md").read_text(encoding="utf-8")
SCRAPE = (ROOT / "workflows" / "job-scrape.md").read_text(encoding="utf-8")
OUT = (ROOT / "workflows" / "job-outcome.md").read_text(encoding="utf-8")
PORTALS = (ROOT / "workflows" / "reference"
           / "cdp-portals.md").read_text(encoding="utf-8")


def flat(s: str) -> str:
    s = " ".join(re.sub(r"^\s*(?:>|#:?|//:?)\s?", "", s, flags=re.M).split())
    return re.sub(r"(?<=[一-鿿，。；：、（）「」])"
                  r" +(?=[一-鿿，。；：、（）「」])", "", s)


class RecruiterPrivacy(unittest.TestCase):
    def test_compound_surnames_are_two_characters(self):
        block, = re.findall(r"COMPOUND_SURNAMES\s*=\s*new Set\(\[(.*?)\]", HELPERS, re.S)
        names = re.findall(r'"([^"]+)"', block)
        self.assertTrue(names)
        self.assertTrue(all(len(n) == 2 for n in names))
        self.assertRegex(HELPERS, r"recruiterSurname:\s*string\s*\|\s*null")

    def test_real_search_and_detail_never_persist_full_names(self):
        import shutil
        import subprocess
        runtime = shutil.which("bun")
        if not runtime:
            node = shutil.which("node")
            if node and int(subprocess.check_output([node, "-p", "process.versions.node.split('.')[0]"])) >= 23:
                runtime = node
        if not runtime:
            self.skipTest("需要能执行 TypeScript 的运行时")
        script = """
import { parseJobCards, parseJobDetail } from './src/helpers.ts'
const jobCardList = ["陈晓春", "欧阳明月", "Alice Doe", "", null, "张女士"].map(
  (recruiterName, i) => ({
    job: {jobId: String(i+1), title: "测试", link: "https://example.org/" + i},
    recruiter: {recruiterName, recruiterTitle: "招聘专员"}
  }))
const {cards} = parseJobCards({flag:1, data:{pagination:{totalPage:1}, data:{jobCardList}}})
console.log(JSON.stringify([...cards, parseJobDetail("", "1", "https://example.org/1")]))
"""
        output = subprocess.check_output([runtime, "-"], input=script, cwd=CLI / "cli", encoding="utf8", timeout=30)
        rows = json.loads(output)
        self.assertEqual([r["recruiterSurname"] for r in rows], ["陈", "欧阳", None, None, None, "张", None])
        self.assertEqual([r["recruiterTitle"] for r in rows[:-1]], ["招聘专员"] * 6)
        for private in ("陈晓春", "欧阳明月", "Alice Doe", "recruiterName"):
            self.assertNotIn(private, output)

    def test_skill_and_mapping_describe_independent_fields(self):
        paragraphs = [flat(s).replace("`", "").replace("*", "") for s in SKILL.split("\n\n")]
        self.assertTrue(any("recruiterSurname" in p and "recruiterTitle" in p and "isHeadhunter" in p
                            and "null" in p for p in paragraphs))
        self.assertTrue(any("recruiterSurname" in p and "详情" in p and "null" in p for p in paragraphs))
        policy, = [p for p in paragraphs if "recruiter.recruiterName" in p and "recruiterSurname" in p]
        self.assertRegex(policy, "不[^。]{0,6}全名")
        self.assertRegex(policy, "非中文[^。]*null")
        self.assertRegex(policy, "recruiterTitle[^。]*(?:职务|角色)")
        for key, source in (("recruiterSurname", "recruiterName"), ("recruiterTitle", "recruiterTitle")):
            row, = [s for s in URLREF.splitlines() if re.match(rf"^\|\s*`?{key}`?\s*\|", s)]
            self.assertIn("recruiter." + source, row)
            if key == "recruiterSurname":
                self.assertRegex(row, r"不[^。]{0,6}全名")

    def test_scrape_preserves_surname_and_declares_its_consumers(self):
        import ingest
        blocks = [json.loads(s)["seen"] for s in re.findall(r"```json\s+(.*?)```", SCRAPE, re.S)
                  if re.match(r'\s*\{\s*"seen"\s*:', s)]
        seen, = blocks
        self.assertTrue(seen)
        for key in ("recruiterSurname", "recruiterTitle"):
            self.assertIn(key, ingest.CARRY)
            self.assertTrue(all(key in item for item in seen.values()))
        row, = [s for s in SCRAPE.splitlines() if re.match(r"^\|\s*`?recruiterSurname`?\s*\|", s)]
        for consumer in ("contact_person", "/job-outcome followup", "/job-interview"):
            self.assertIn(consumer, row)
        self.assertRegex(row, "称呼[^。]*(?:群发|个人|专门)")
        self.assertRegex(row, "缺失[^。]*(?:降级|退回)")
        self.assertRegex(row, "只[^。]*姓[^。]*不[^。]*全名")

    def test_outcome_prefills_before_optional_question_and_preserves_status(self):
        section, = [flat(s).replace("*", "").replace("`", "") for s in re.split(r"(?m)^#{2,3} ", OUT)
                    if "recruiterSurname" in s and "contact_person" in s]
        self.assertRegex(section, r"recruiterSurname[^。]*有值[^。]*填[^。]*姓[^。]*(?:不要|免|不必)问")
        self.assertRegex(section, r"(?:取不到|缺失|没有)[^。]*才问[^。]*有值[^。]*跳过")
        self.assertRegex(section, r"(?:聊天框|对方|联系)[^？]*谁？")
        self.assertRegex(section, r"只[^。]*姓[^。]*称呼[^。]*不要全名[^。]*不要电话[^。]*不要微信")
        self.assertRegex(section, r"留空[^。]*(?:别|不)编")
        self.assertRegex(section, r"(?:不许|不得|禁止|不)[^。]{0,6}改\s*status")
        self.assertRegex(section, r"(?:别|不要|禁止)[^。]*recruiterTitle[^。]*姓名")
        self.assertNotRegex(section, r"只有[^。]{0,6}推不出来")
        self.assertRegex(section, rf"{len(ap.DERIVABLE_TRACKER_COLS)}\s*个空列[^。]*不[^。]*问[^。]*compIndustry")


class RoleAndNameAreIndependent(unittest.TestCase):
    def test_title_does_not_supply_a_personal_name(self):
        from tests.test_reference_behavior import _cli
        import jd_store
        self.assertTrue({"recruiter", "recruiterTitle"}.issubset(jd_store.MERGE_FIELDS))

        from unittest.mock import patch
        row = {"title": "示例岗位"}
        data = {"recruiterTitle": "猎头顾问"}
        with patch.object(jd_store, "_seen_stamped", return_value=(None, {"one": row}, None)), \
                patch.object(jd_store, "load", return_value=data):
            merged = jd_store.merge_into_seen("synthetic", apply=False)
        self.assertEqual(merged["filled"], {"recruiterTitle": 1})
        self.assertEqual(_cli.counterpart_of(row["recruiterTitle"]), "猎头")
        self.assertNotIn("recruiter", row)

class WritingWhoReadsItDoesNotMakeYouAReader(unittest.TestCase):
    """第三次踩同一个坑：一句「谁在读它」被数成了一个读者。"""

    def test_only_consumers_count_towards_the_warning(self):
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        with TemporaryDirectory() as tmp, patch.object(ap, "ROOT", pathlib.Path(tmp)), \
                patch.object(ap._cli, "pick_user", return_value="u"):
            tracker = ap.ROOT / "users/u/job_search_tracker.csv"
            tracker.parent.mkdir(parents=True)
            tracker.write_text("company,contact_person\nA,\n", encoding="utf8")
            for rel in ("tools/tracker.py", "tools/audit_pipeline.py", "workflows/job-scrape.md",
                        "workflows/one.md", "tools/unrelated.py"):
                p = ap.ROOT / rel
                p.parent.mkdir(exist_ok=True)
                p.write_text("contact_person" + ("_other" if "unrelated" in rel else ""), encoding="utf8")
            self.assertEqual(ap.check_tracker_columns_nobody_fills({}, {}), [])
            (ap.ROOT / "tools/two.py").write_text("contact_person", encoding="utf8")
            issue, = ap.check_tracker_columns_nobody_fills({}, {})
            self.assertEqual(issue[0], "warn")
            for name in ("one.md", "two.py"):
                self.assertIn(name, issue[2])
            for name in ("tracker.py", "audit_pipeline.py", "job-scrape.md", "unrelated.py"):
                self.assertNotIn(name, issue[2])
            tracker.write_text("company,contact_person\nA,陈\n", encoding="utf8")
            self.assertEqual(ap.check_tracker_columns_nobody_fills({}, {}), [])

    def test_the_reported_readers_are_all_real(self):
        """现算：报出来的每个文件都不许是「只写了列名的说明」。"""
        user_or_skip()   # 没有真实数据可读时 skip（见 tests/_live.py）
        got = ap.check_tracker_columns_nobody_fills({}, {})
        if not got:
            self.skipTest("没有触发")
        msg = got[0][2]
        for bad in ("job-scrape.md", "audit_pipeline.py", "tracker.py"):
            with self.subTest(bad=bad):
                self.assertNotIn(bad, msg)


class TheSignalItLeansOnIsReal(unittest.TestCase):
    """现算：那一列真的还空着，而猎聘真的占了他大半个库。"""

    def _user(self):
        p = ROOT / ".active_user"
        if not p.is_file():
            self.skipTest("没有活动用户")
        return user_or_skip()

    def test_the_column_is_still_empty(self):
        """**填上之后这条会 skip。** 那时把上面的实测数更新掉，别删了它。"""
        f = ROOT / "users" / self._user() / "job_search_tracker.csv"
        if not f.is_file():
            self.skipTest("还没有投递记录")
        with f.open(encoding="utf-8-sig") as handle:
            rows = list(csv.DictReader(handle))
        n = sum(1 for r in rows if (r.get("contact_person") or "").strip())
        if n:
            self.skipTest(f"已经填了 {n}/{len(rows)} —— 那条链路开始生效了")
        self.assertEqual(n, 0)

    def test_liepin_search_supplies_most_of_the_library(self):
        """**这是整条的支点。** 猎聘占比很小时，改它的 CLI 换不来什么。"""
        user = self._user()
        f = ROOT / "users" / user / "job_scraper" / "seen_jobs.json"
        if not f.is_file():
            self.skipTest("还没抓过职位")
        seen = _cli.seen_of(_cli.load_json_stamped(f)[0])
        if len(seen) < 200:
            self.skipTest("库太小")
        n = sum(1 for e in seen.values()
                if isinstance(e, dict) and e.get("portal") == "liepin-search")
        self.assertGreater(n, len(seen) * 0.5,
                           f"猎聘搜索只占 {n}/{len(seen)} —— 这一节的论点要重看")

    def test_the_title_field_would_not_have_helped(self):
        """**它标的是角色，不是人** —— 判据是同一个值挂在好几个人身上。

        「取值看着像职务」是肉眼判断，机器判不了；而「一个 `recruiterTitle`
        对应 N 个不同的 `recruiterId`」是能算的，而且正是「它不是人名」
        这句话的定义。
        """
        fx = (CLI / "cli" / "tests" / "fixtures" / "search-response.json")
        if not fx.is_file():
            self.skipTest("没有抓取样本")
        raw = json.loads(fx.read_text(encoding="utf-8"))
        cards = raw["data"]["data"]["jobCardList"]
        by = {}
        for c in cards:
            r = c.get("recruiter") or {}
            t, rid = r.get("recruiterTitle"), r.get("recruiterId")
            if t and rid:
                by.setdefault(t, set()).add(rid)
        self.assertTrue(by, "样本里一个 recruiterTitle 都没有")
        most = max(len(v) for v in by.values())
        self.assertGreaterEqual(
            most, 5,
            f"最多只有 {most} 个人共用同一个 recruiterTitle —— "
            f"它开始像人名了，这一节的论点要重看")

    def test_the_name_field_is_there_to_take(self):
        fx = (CLI / "cli" / "tests" / "fixtures" / "search-response.json")
        if not fx.is_file():
            self.skipTest("没有抓取样本")
        raw = json.loads(fx.read_text(encoding="utf-8"))
        cards = raw["data"]["data"]["jobCardList"]
        has = [c for c in cards if (c.get("recruiter") or {}).get("recruiterName")]
        self.assertEqual(len(has), len(cards), "有卡片没带 recruiterName")


if __name__ == "__main__":
    unittest.main()
