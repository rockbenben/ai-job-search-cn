"""A masked name cannot identify an employer for matching or group follow-ups."""
import io
from contextlib import redirect_stdout
from unittest.mock import patch
import sys
import re
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import _cli  # noqa: E402
import build_dashboard as B  # noqa: E402
import export_web_data as X  # noqa: E402
import followups as F  # noqa: E402


class TheJudgeHasOneHome(unittest.TestCase):
    def test_it_lives_in_cli(self):
        self.assertTrue(_cli.is_anonymous_employer("某知名公司"))
        self.assertFalse(_cli.is_anonymous_employer("鲸涛科技"))

    def test_the_export_forwards_to_it(self):
        """抄第二份就等着两处分叉。"""
        self.assertIs(X.is_anonymous_employer, _cli.is_anonymous_employer)

    def test_it_is_not_anchored_to_the_start(self):
        """平台常写「上海某大型物流公司」——绑 `^某` 会漏掉一半。"""
        self.assertTrue(_cli.is_anonymous_employer("上海某大型物流公司"))
        for w in ("保密", "未公开"):
            with self.subTest(w=w):
                self.assertTrue(_cli.is_anonymous_employer(f"{w}企业"))


class MatchTrackerDoesNotMatchOnAMask(unittest.TestCase):
    """一条没有链接的投递记录，不许靠脱敏公司名认领别的岗。"""

    ROW = {"source": "", "company": "某知名公司", "role": "AI产品经理"}

    def test_a_masked_row_claims_nothing(self):
        job = {"company": "某知名公司", "title": "AI产品经理（Agent方向）"}
        self.assertIsNone(
            B.match_tracker(job, "https://www.liepin.com/a/9.shtml", [self.ROW]),
            "脱敏串把一个没投过的岗认成已投")

    def test_a_real_name_still_matches(self):
        """**别把回退整条关掉**——手工记的行本来就常常没有链接，
        具名公司靠 company+role 认回来是这条回退存在的理由。"""
        row = {"source": "", "company": "鲸涛科技", "role": "AI产品经理"}
        self.assertIsNotNone(
            B.match_tracker({"company": "鲸涛科技", "title": "AI产品经理（Agent方向）"},
                            "https://x/job/9", [row]))

    def test_a_masked_row_with_a_link_still_matches(self):
        """链接是可靠的键，脱敏与否都不影响它——这条路不许被误伤。"""
        url = "https://www.liepin.com/a/9.shtml"
        row = {"source": url, "company": "某知名公司", "role": "AI产品经理"}
        self.assertIsNotNone(
            B.match_tracker({"company": "某知名公司", "title": "AI产品经理"}, url, [row]))

    def test_identical_names_do_not_claim_other_jobs(self):
        for company in ("保密", "某知名公司", "未公开企业"):
            row = dict(self.ROW, company=company)
            job = dict(company=company, title=row["role"])
            for i in range(5):
                self.assertIsNone(B.match_tracker(job, f"https://example.org/{i}", [row]))


class FollowUpsClusterByCompanyButNotByMask(unittest.TestCase):
    def test_a_real_name_clusters(self):
        self.assertEqual(F.cluster_key("鲸涛科技"), "鲸涛科技")

    def test_a_mask_never_clusters(self):
        for c in ("某知名公司", "某上海互联网公司", "保密", ""):
            with self.subTest(c=c):
                self.assertEqual(F.cluster_key(c), "",
                                 f"「{c}」被当成了一家具体的公司")


class TheClusterNoteSaysWhatToDo(unittest.TestCase):
    """渲染层：同公司的几笔要挨着，而且只提示一次。"""

    SRC = (ROOT / "tools" / "followups.py").read_text(encoding="utf-8")

    def test_scores_cluster_named_jobs_and_leave_masks_and_other_groups_separate(self):
        rows = [dict(company=c, role=f"角色{n}", score=n, channel="", due=True,
                     agency=agency, n_followups=0, quiet_days=10, why_not="")
                for c, n, agency in (("甲公司", 60, False), ("乙公司", 95, False),
                                      ("甲公司", 98, False), ("保密", 93, False),
                                      ("保密", 50, False), ("甲公司", 30, True))]
        output = io.StringIO()
        with (patch.object(F._cli, "pick_user", return_value="u"),
              patch.object(F, "load_rows", return_value=rows),
              patch.object(F, "agency_map", return_value={}),
              patch.object(F, "score_map", return_value={}),
              patch.object(F, "assess", side_effect=lambda row, *args: row),
              redirect_stdout(output)):
            self.assertEqual(F.main([]), 0)
        text = output.getvalue()
        self.assertEqual(re.findall(r"角色(\d+)", text), ["30", "98", "60", "95", "93", "50"])
        self.assertEqual(len(re.findall(r"(?:催|发)一条", text)), 1)
        self.assertRegex(text, r"角色98[^\n]*\n[^\n]*组[^。\n]*2 个岗[^。\n]*(?:催|发)一条")

    def test_no_sentinel_character_in_the_key(self):
        """公司名是自由文本，任何可打印前缀都可能真撞上；
        不可打印的（`\\x00`）则会把源文件写成无法解析的东西——实测栽过。"""
        seg = self.SRC[self.SRC.index("def _k("):][:1400]
        self.assertNotIn(chr(0), self.SRC, "源码里混进了空字节")
        # 键 2026-08-23 从 `(c, 0)` 变成 `(c, 平台, 0)` —— 猎聘和 BOSS 上的两个岗
        # 不是一个对话框，判据见 `test_one_message_cannot_reach_two_apps`。
        # **这一条验的是「元组，不是拼串」**，元数不该写死。
        self.assertRegex(seg, r"return \(c, [^)]*0\) if c else",
                         "键不是元组，又回到哨兵字符拼串了")
        self.assertNotRegex(seg, r'c \+ ["\']|f"\{c\}', "公司名被拼进了字符串键")


class MaskRecognition(unittest.TestCase):
    def test_consumers_agree_when_the_sample_changes(self):
        for names in (["某公司", "保密", "鲸涛科技"], ["甲公司", "乙公司", "未公开"]):
            masked = [name for name in names if _cli.is_anonymous_employer(name)]
            self.assertEqual(masked, [name for name in names if not F.cluster_key(name)])

    def test_adding_a_named_company_keeps_the_mask_count(self):
        names = ["某知名公司", "保密", "未公开", "测试公司"]
        self.assertEqual(sum(_cli.is_anonymous_employer(name) for name in names), 3)
        names.append("另一家测试公司")
        self.assertEqual(sum(_cli.is_anonymous_employer(name) for name in names), 3)

if __name__ == "__main__":
    unittest.main()
