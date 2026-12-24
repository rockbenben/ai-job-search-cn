# -*- coding: utf-8 -*-
"""催 38 个猎头之前，没有任何地方说过「先看一眼邮箱」。

`followups.py` 把该催的清单切成两组，而**猎头那一组恰好就是邮件够得着的那半边**。
`job-gmail-sync.md` 开头那张渠道表自己写着：

    BOSS 直聘        站内聊天框，全程不发邮件      完全看不见
    猎聘 · 猎头代招   邮件 / 微信居多              看得见
    猎聘 · 企业直招   站内信为主                  多半看不见

实测活动用户 2026-08-23：该催的 75 个里 **38 个是猎头**，正好过半。而
`/job-gmail-sync` 在整个仓库里只出现在面板的命令总览和几处交叉引用里 ——
**没有任何一处说过它该在催进度之前跑。**

代价不是「多跑一条命令」：对面已经回过邮件、而你没记，这时候再发一条
「想问下进度」，在顾问那儿是减分的；而且那封回信里往往就有你要问的答案
（岗位还在不在、用人方什么反馈 —— 正是同一份文档让你去问的那两条）。

没有 Gmail 读取能力时照常催，但要说一句「邮件那一路没查过」——
同这个仓库那条「『没查』和『查过没有』是两件事」。
"""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import followups as F  # noqa: E402

OUTCOME = (ROOT / "workflows" / "job-outcome.md").read_text(encoding="utf-8")
GMAIL = (ROOT / "workflows" / "job-gmail-sync.md").read_text(encoding="utf-8")


from tests.test_outcome_followup import followup_section


class MailBeforeFollowup(unittest.TestCase):
    def test_agency_mail_check_precedes_followup_and_direct_checks(self):
        seg = followup_section(OUTCOME)
        sync = re.search(r"(?m)^/job-gmail-sync\b", seg).start()
        self.assertLess(sync, seg.index("python tools/followups.py --all"))
        agency, _ = re.split(r"(?m)^直招[^\n]*投递记录", seg, maxsplit=1)
        self.assertRegex(agency[:sync], r"猎头[^。]*邮件[^。]*BOSS[^。]*不发邮件[^。]*job-gmail-sync\.md")
        self.assertNotRegex(agency, r"(?m)^\s*\|")
        self.assertRegex(agency, r"顾问[^。]*(?:减分|负面|打扰)[^。]*(?:答案|反馈)")
        self.assertRegex(agency, r"已回[^。]*(?:摘掉|排除|移除)")
        self.assertRegex(agency, r"(?:没有|缺少|无)\s*Gmail[^。]*(?:照常|继续)[^。]*(?:没查|未查)")
        self.assertRegex(agency, r"直招[^。]*(?:不受影响|不依赖|照常)")

    def test_mail_visibility_and_missing_connector(self):
        self.assertRegex(GMAIL, r"(?m)^\|[^\n]*猎头代招[^\n]*邮件[^\n]*(?:看得见|可见)")
        self.assertRegex(GMAIL, r"(?m)^\|[^\n]*BOSS[^\n]*不发邮件[^\n]*(?:看不见|不可见)")
        self.assertRegex(GMAIL, r"Gmail[^。]*不可用[^。]*连接")
        self.assertRegex(GMAIL.split("list_labels", 1)[0], r"(?m)^\|[^\n]*BOSS[^\n]*不发邮件")
        self.assertIn("list_labels", GMAIL)

    def test_actual_recipient_groups_and_quiet_days(self):
        from unittest.mock import patch
        from contextlib import redirect_stdout
        import io

        rows = [dict(company=name, role="测试", source=name, date="2025-01-01", status="applied")
                for name in ("代理甲", "直聘乙")]
        output = io.StringIO()
        with (patch.object(F._cli, "pick_user", return_value="u"),
              patch.object(F, "load_rows", return_value=rows),
              patch.object(F, "agency_map", return_value={"代理甲": True, "直聘乙": False}),
              patch.object(F, "score_map", return_value={}), redirect_stdout(output)):
            self.assertEqual(F.main(["--all", "--today", "2025-02-01"]), 0)
        self.assertRegex(output.getvalue(), r"(?s)猎头[^。\n]*顾问.*代理甲.*直招[^。\n]*HR.*直聘乙")
        self.assertIn(f"{F.QUIET_DAYS} 天", output.getvalue())
        seg = followup_section(OUTCOME)
        self.assertRegex(seg, r"(?:资格|条件)[^。]*--all[^。]*为准")
        self.assertNotRegex(seg, r"故意早于")
        self.assertRegex(seg, r"少于(?:两|2)次")
        self.assertRegex(seg, r"岗[^。]{0,12}还在招")
        self.assertRegex(seg, r"用人方[^。]{0,12}反馈")


class TheToolDoesNotDecideItIsTimeToChase(unittest.TestCase):
    """催不催是用户的判断 —— 工具不按天数替他提议。

    2026-08-29 用户裁定（`AGENTS.md`「跟进归用户，工具不催」，原话）：

    > **任何地方都不要把「催一遍」印成下一步。** ……
    > `/job-outcome followup` 这条命令保留，他想催的时候敲得到。
    > **撤的是「工具替他决定该催了」**，不是这个能力。

    那次改的是 `doctor.py` 与 `build_dashboard.py`（终端与面板的「下一步」），
    钉它的守卫扫的也是那两个工具 —— **一条都不扫 `workflows/`**。
    于是 `/job-outcome` 自己那一支活了下来：裸命令列完在跑投递表之后，
    「安静满 10 天、且跟进次数少于两次」就自动加一句
    「这几个已经没动静了——要不要我起草一条跟进？」。

    那正是「工具替他决定该催了」。2026-09-02 通读时发现，同 `JD_READERS` /
    `GUARDS` / `WRITERS` 那三次一个形状：**规则立在总纲，落在某一面的那处漏了。**

    分界照裁定走：**数据照列**（安静几天、跟过几次是统计，用户自己看得出），
    **动作不替他决定**（不主动提议起草），而 `followup` 参数照旧。
    """

    def _step1(self) -> str:
        section, = [s for s in re.split(r"(?m)^## ", OUTCOME) if "followups.py --records" in s]
        return section

    def _body(self, seg: str) -> str:
        return "\n".join(l for l in seg.splitlines()
                         if not l.lstrip().startswith(">"))

    def test_the_columns_are_still_there(self):
        """控制用例：统计那两列**不许**跟着一起撤 —— 撤的是动作，不是数据。"""
        b = self._body(self._step1())
        self.assertRegex(b, r"(?:安静|静默|联系)[^。]*(?:天|日)")
        self.assertRegex(b, r"(?:几次跟进|跟进次数|跟进过几次)")

    def test_it_does_not_offer_to_draft_one(self):
        body = self._body(self._step1())
        self.assertNotRegex(body, r"就在表下面加一句|主动建议起草")
        self.assertRegex(body, r"(?:不要|禁止|不得|不主动)[^。]*(?:起草|提议跟进)")

    def test_the_explicit_entry_survives(self):
        self.assertRegex(followup_section(OUTCOME), r"(?:只有|唯一)[^。]*followup\s*参数")


if __name__ == "__main__":
    unittest.main()
