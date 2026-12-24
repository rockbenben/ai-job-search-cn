# -*- coding: utf-8 -*-
"""催猎头和催 HR 该问的不是同一件事，而起草那一步给两类的内容一模一样。

`followups.py` 把清单分成两组，并在抬头上印出各自的道理：

> **猎头代招**：顾问有推荐费驱动，多半会回，还能问出「岗位还在不在」
> 「用人方那边什么反馈」。这批性价比最高，先做。
>
> **企业直招**：BOSS 是聊天框，随时能追一句；猎聘/智联走站内信，
> 多半没有对话入口。具名的公司还能同时找人内推。

也就是说**工具那一侧早就知道两类该问什么**。而 `job-outcome.md` 的起草步骤
第 3 条给两类写的是同一句：「一句客气地问进度」。第 4 步那张表只管**形态**
（多长、发到哪儿），一个字都没管**问什么**。

两个问题只有猎头答得上：

- **「这个岗现在还在招吗」** —— 投出去之后岗位关掉，平台不会通知你。
  实测活动用户 2026-08-23：库里 **20 个岗已下线**，其中 6 个是浏览器实抓时
  看见页面写着「该职位已暂停招聘」。
- **「用人方那边有没有给到反馈」** —— HR 答不了这一问，**他自己就是用人方**。

而直招那边不加这两问：真正能改变结果的是找人内推，那是另一条动作。
"""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import followups as F  # noqa: E402

OUTCOME = (ROOT / "workflows" / "job-outcome.md").read_text(encoding="utf-8")
FU = (ROOT / "tools" / "followups.py").read_text(encoding="utf-8")


def _draft() -> str:
    from tests._rule_sections import followup_parts
    return followup_parts(OUTCOME)[0]


class TheDraftStepBranchesOnWho(unittest.TestCase):
    def test_both_questions_are_for_the_recruiter(self):
        lines = _draft().replace("**", "").splitlines()
        agency, = [s for s in lines if re.match(r"\s*-\s*猎头", s)]
        self.assertRegex(agency, r"(?:还在招|仍在招|是否在招|尚在招聘)")
        self.assertRegex(agency, r"(?:用人方|雇主|客户).{0,12}反馈")
        self.assertRegex(agency, r"HR.{0,10}(?:答不了|无法回答).{0,20}用人方")
        self.assertRegex(agency, r"(?:关闭|关掉|停招).{0,10}平台.{0,6}不.{0,4}通知")
        direct = " ".join(_draft().split()).replace("**", "")
        self.assertRegex(direct, r"直招.{0,12}不(?:加|问).{0,6}两问")
        self.assertRegex(direct, r"内推.{0,26}具名.{0,20}(?:另|独立)")
        self.assertRegex(direct, r"猎头.{0,25}进度.{0,10}(?:两个|两问)")

    def test_only_a_confirmed_end_stops_followups(self):
        from datetime import date
        text = " ".join(_draft().split()).replace("`", "")
        self.assertRegex(text, r"(?:单凭|仅凭|仅).{0,10}下线.{0,5}不.{0,10}(?:结果|终结)")
        self.assertRegex(text, r"(?:明确回复|确认).{0,32}结束.{0,25}rejected.{0,8}reason=.closed.")
        self.assertRegex(text, r"(?:别|不再|停止).{0,12}跟进")
        for status, due in (("applied", True), ("rejected", False)):
            row = dict(date="2025-01-01", status=status, reason="closed" if not due else "")
            self.assertIs(F.assess(row, date(2025, 1, 15), 7)["due"], due)

    def test_it_does_not_duplicate_the_form_table(self):
        """第 4 步那张表管形态（多长、发到哪儿）。这一条只管问什么 ——
        抄过来两处就会各长各的（这个仓库的常客）。"""
        seg = _draft()
        self.assertRegex(" ".join(seg.split()), r"表.{0,12}(?:形态|格式|长度)")
        for w in ("2-3 句", "站内私信", "BOSS 直聘"):
            with self.subTest(w=w):
                self.assertNotIn(w, seg, f"把第 4 步那张表的「{w}」抄过来了")
        rows = re.findall(r"^\s*\|", seg, re.M)
        self.assertEqual(rows, [], "这一条自己又画了一张表")

    def test_the_original_three_beats_survive(self):
        """重申兴趣 / 价值提醒 / 问进度 —— 那三句是两类共用的骨架。"""
        seg = _draft()
        for beat in (r"(具体岗位|该岗|这个岗).{0,6}兴趣", r"具体.{0,8}价值",
                     r"(客气|礼貌).{0,8}进度", r"不.{0,4}施压"):
            self.assertRegex(seg, beat)

    def test_the_length_and_salutation_rules_survive(self):
        seg = _draft()
        self.assertRegex(seg, r"60\s*[-到至]\s*120\s*字")
        self.assertIn("contact_person", seg)


class TheReasonComesFromTheToolNotFromNowhere(unittest.TestCase):
    """判据是引用工具已经在印的那两段。它们变了，这一条要跟着。"""

    def test_the_agency_blurb_still_says_it(self):
        self.assertIn("还能问出「岗位还在不在」", FU,
                      "猎头那组的抬头改了 —— 起草那一步引的是它")
        self.assertIn("「用人方那边什么反馈」", FU)

    def test_the_direct_blurb_still_mentions_referral(self):
        self.assertIn("具名的公司还能同时找人内推", FU)

    def test_the_draft_step_quotes_them(self):
        seg = _draft()
        self.assertIn("followups.py", seg, "没说清判据出自哪里")
        self.assertRegex(seg, r"(?:岗位还在不在|仍在招|还在招|是否在招)")

    def test_the_two_groups_still_exist(self):
        self.assertIn("猎头代招 —— 催顾问", FU)
        self.assertIn("企业直招 —— 催 HR", FU)

    def test_the_tool_can_still_tell_them_apart(self):
        """分不出猎头还是直招时，这条分支就无从执行 —— `agency_map` 是那道判据。"""
        self.assertTrue(hasattr(F, "agency_map"))


class TheExpiryLoopIsReal(unittest.TestCase):
    """第一问的价值建立在「岗位真会悄悄关掉」上。哪天不成立了，这段要重写。"""

    def test_the_store_records_expiry(self):
        import json
        p = ROOT / ".active_user"
        if not p.is_file():
            self.skipTest("没有活动用户")
        u = p.read_text(encoding="utf-8").strip()
        sp = ROOT / "users" / u / "job_scraper" / "seen_jobs.json"
        if not sp.is_file():
            self.skipTest("这个用户还没有职位库")
        seen = json.loads(sp.read_text(encoding="utf-8"))["seen"]
        n = sum(1 for v in seen.values()
                if isinstance(v, dict) and v.get("status") == "expired")
        if not n:
            self.skipTest("这份库里还没有已下线的岗")
        self.assertGreater(n, 0)

    def test_closed_is_a_supported_rejection_reason(self):
        import sys
        sys.path.insert(0, str(ROOT / "tools"))
        import tracker
        self.assertIn("closed", tracker.REASON_LABEL)
        self.assertIn("rejected", tracker.FINAL_STATUSES)
        self.assertNotIn("记成 `expired`", _draft())


if __name__ == "__main__":
    unittest.main()
