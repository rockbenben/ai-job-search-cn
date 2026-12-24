# -*- coding: utf-8 -*-
"""开场白发进了聊天框，而催的那条按规则要写成一封带主题行的信 —— 粘回同一个框。

`_cli.has_chat_box` 对**猎头代招一律返回「有聊天框」**（它的判据 1：猎头本人
可联系，平台不影响），`send_hint` 据此给这批岗印的是：

> 粘到和猎头顾问的对话框，先打招呼，再投简历

也就是说，开场白是发进会话里的。而 `job-outcome.md` Step 2b 那张形态表原来
只有一行管猎头：「猎头有自己的联系方式（邮件 / 微信居多），**有主题行**，
复用这次投递的那句抬头 | **60-120 字**」。**同一个岗，发的时候是聊天框，
催的时候变成一封信。** 而那张表自己下一行就写着：60-120 字在聊天框里
「是一堵墙，多数人不会读完」。

实测活动用户 2026-08-25：

    85 笔投递里「猎头 + 有聊天框」        44 笔（52%）
    `followups.py` 当天该催的猎头代招      38 个（抬头标着「性价比最高，先做」）

## 根子：把「回音走哪儿」当成了「催的时候发哪儿」

`job-gmail-sync.md` 那张渠道表的列头是「**回音一般走哪儿**」，说的是顾问
**回你**的时候用什么（猎头「邮件 / 微信居多」）。而催的时候要用的是
**你现在够得着他的那条路**。**该催的按定义就是还没回过的那批** ——
没回过的人，多半没给过你邮箱或微信。

## 借了顺序，没借结论

`test_the_followup_table_has_a_precedence` 那条守卫里一直写着
`assertIs(_cli.has_chat_box("猎聘", True), True)` —— **它一直在证明表是错的，
只是那个断言从没被读出这层意思**：当时对齐的只是「猎头先行」这个顺序，
发送侧的**结论**没跟过来。同源了一半，比不同源更难发现，因为断言全绿。
"""
import csv
import pathlib
import re
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import _cli  # noqa: E402
import tracker as tk  # noqa: E402

OUT = (ROOT / "workflows" / "job-outcome.md").read_text(encoding="utf-8")
GM = (ROOT / "workflows" / "job-gmail-sync.md").read_text(encoding="utf-8")


def flat(s: str) -> str:
    s = " ".join(re.sub(r"^\s*(?:>|#:?)\s?", "", s, flags=re.M).split())
    return re.sub(r"(?<=[一-鿿，。；：、（）「」])"
                  r" +(?=[一-鿿，。；：、（）「」])", "", s)


def table() -> str:
    from tests._rule_sections import followup_table
    return followup_table(OUT)


def rows() -> list:
    return [ln.strip() for ln in table().splitlines()
            if ln.strip().startswith("|") and "---" not in ln][1:]


class TheTableAsksTheRightQuestion(unittest.TestCase):
    def test_the_header_is_not_the_platform(self):
        """**分的本来就不是平台。** 表头写「平台」，人就会照平台填。"""
        key, form, length = [s.strip() for s in table().strip().splitlines()[0].strip("|").split("|")]
        self.assertRegex(key, r"手上|可用|已有|联系方式")
        self.assertNotEqual(key, "平台")
        self.assertRegex(form, r"形态|形式|格式")
        self.assertRegex(length, r"长度|字数|篇幅")

    def test_it_says_so_in_words(self):
        from tests._rule_sections import followup_parts
        intro = flat(followup_parts(OUT)[1].split("|")[0])
        self.assertRegex(intro, r"不.{0,12}平台")
        self.assertRegex(intro, r"(?:真有|可用|已有|能用).{0,8}联系方式")


class TheAgencyTierIsSplitByChannel(unittest.TestCase):
    def _agency(self):
        return [r for r in rows() if "猎头" in r]

    def test_there_are_two_agency_rows(self):
        self.assertEqual(len(self._agency()), 2,
                         "猎头那一档该是两行：有联系方式 / 只有会话")

    def test_the_chat_row_is_short(self):
        """**这是修掉的那一处。** 60-120 字粘进聊天框就是一堵墙。"""
        r, = [row for row in self._agency() if re.search(r"(?:只有|仅有|仅限).{0,6}(?:会话|聊天)", row)]
        self.assertIn("2-3 句", r)
        self.assertIn("没有主题行", r)

    def test_the_chat_row_is_the_common_case(self):
        """不说这句，执行者会默认走上面那行 —— 而那行才是少数。"""
        r, = [row for row in self._agency() if re.search(r"(?:只有|仅有|仅限).{0,6}(?:会话|聊天)", row)]
        self.assertRegex(flat(r), r"(?:从没回|未回复|没回过).{0,15}(?:多半|常见|多数)")

    def test_the_mail_row_survives_but_is_conditional(self):
        """有邮箱/微信时那条路是对的 —— 别把它一起删了。"""
        r = next(r for r in self._agency() if "邮箱" in r)
        self.assertIn("60-120 字", r)
        self.assertIn("主题行", r)
        self.assertRegex(flat(r), r"(?:回过|回复过|有过回复).{0,12}(?:断|中止|未再回复)")


class TheReasonIsRecorded(unittest.TestCase):
    def test_contact_availability_overrides_reply_statistics(self):
        note = flat(table()).replace("**", "")
        for key in ("_cli.has_chat_box", "send_hint", "job-gmail-sync.md"):
            self.assertIn(key, note)
        self.assertRegex(note, r"猎头.{0,16}(?:平台|会话).{0,10}聊天框")
        self.assertRegex(note, r"聊天框.{0,35}(?:太长|读不完|不会读完|不宜长信)")
        self.assertRegex(note, r"(?:没|未)回.{0,24}(?:邮箱|微信)")
        header = next(l for l in GM.splitlines() if l.startswith("| 渠道 |"))
        self.assertRegex(header, r"回音|回复")
        row = next(l for l in GM.splitlines() if "猎聘" in l and "猎头代招" in l and "|" in l)
        self.assertRegex(row, r"邮件.{0,6}微信.{0,5}(?:居多|常见|为主)")

    def test_send_hint_and_chat_table_agree(self):
        self.assertIs(_cli.has_chat_box("猎聘", True), True)
        hint = _cli.send_hint("猎聘", True)
        self.assertRegex(hint, r"猎头|顾问")
        self.assertRegex(hint, r"(?:对话框|聊天框).*打招呼.*投简历")
        self.assertNotRegex(hint, r"邮件|主题行")
        self.assertRegex(flat(table()), r"猎头.{0,20}(?:会话|聊天框)")


class TheTwoQuestionsStillFit(unittest.TestCase):
    def test_cut_preface_not_questions(self):
        note = flat(table()).replace("**", "")
        self.assertRegex(note, r"2[-–到]3\s*句.{0,35}(?:两问|两个问题)")
        self.assertRegex(note, r"(?:砍|删|减|省).{0,6}铺垫")
        self.assertRegex(note, r"不.{0,16}(?:砍|删|减).{0,6}(?:问题|一问)|不是问题")
        from tests._rule_sections import followup_parts
        draft = flat(followup_parts(OUT)[0]).replace("**", "")
        self.assertRegex(draft, r"猎头.{0,20}还在招.{0,15}用人方.{0,10}反馈")
        self.assertRegex(draft, r"HR.{0,25}就是用人方")
        self.assertRegex(draft, r"直招.{0,10}(?:不加|不问|省去).{0,6}两问")


class TheNeighbouringRulesSurvive(unittest.TestCase):
    def test_the_platform_rows_are_still_scoped_to_direct_hire(self):
        for p in ("BOSS 直聘", "猎聘 / 智联 / 前程"):
            with self.subTest(platform=p):
                r = next(r for r in rows() if r.startswith(f"| **{p}**")
                         or r.startswith(f"| {p}"))
                self.assertIn("直招", r)

    def test_the_referral_row_survives(self):
        self.assertTrue(any("内推 / 认识的人" in r for r in rows()))

    def test_unjudged_still_does_not_guess(self):
        s = flat(table())
        self.assertRegex(s, r"(?:判不出|未知|不确定|无法判断).{0,10}猎头|agency_map.{0,8}None")
        self.assertRegex(s, r"不猜|不推断|禁止猜测")
        self.assertRegex(s, r"按平台.{0,10}(?:写|走|处理)")

    def test_the_precedence_note_survives(self):
        self.assertRegex(flat(table()), r"先.{0,8}猎头|猎头优先")

    def test_the_sync_before_nudge_rule_survives(self):
        self.assertRegex(flat(OUT), r"先同步.{0,8}(?:再|后)(?:催|跟进)")


class TheSignalItLeansOnIsReal(unittest.TestCase):
    """现算：他这批投递真的过半是「猎头 + 有聊天框」。"""

    def _split(self):
        p = ROOT / ".active_user"
        if not p.is_file():
            self.skipTest("没有活动用户")
        u = ROOT / "users" / _cli.pick_user("", root=ROOT)
        f, t = u / "job_scraper" / "seen_jobs.json", u / "job_search_tracker.csv"
        if not (f.is_file() and t.is_file()):
            self.skipTest("还没有职位库或投递记录")
        seen = _cli.seen_of(_cli.load_json_stamped(f)[0])
        byurl = {e.get("url"): e for e in seen.values()
                 if isinstance(e, dict) and e.get("url")}
        with t.open(encoding="utf-8-sig") as stream:
            rows_ = list(csv.DictReader(stream))
        if len(rows_) < 20:
            self.skipTest("投递太少")
        n_chat_agency = 0
        for r in rows_:
            e = byurl.get((r.get("source") or "").strip()) or {}
            hh = _cli.via_headhunter(e) if e else None
            if hh is True and _cli.has_chat_box(tk.channel_of(r), hh) is True:
                n_chat_agency += 1
        return n_chat_agency, len(rows_)

    def test_the_chat_agency_group_is_the_majority(self):
        """**支点。** 它占比很小时，这一条改的是边角。"""
        n, total = self._split()
        self.assertGreater(n, total * 0.3,
                           f"「猎头 + 有聊天框」只有 {n}/{total} —— 这一节的论点要重看")

    def test_the_old_rule_would_have_hit_every_one_of_them(self):
        """旧表对猎头**没有分支** —— 命中的就是全部，不是一部分。"""
        for hh_portal in ("猎聘", "BOSS 直聘", "智联招聘", ""):
            with self.subTest(portal=hh_portal):
                self.assertIs(_cli.has_chat_box(hh_portal, True), True)


if __name__ == "__main__":
    unittest.main()
