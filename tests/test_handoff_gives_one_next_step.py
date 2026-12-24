"""`/job-setup` 结束时只给一条「下一步」，不摆一个命令菜单。

## 规矩是仓库自己立的

`tools/doctor.py` 顶上的设计约束第 4 条：

    最后一定要给出「下一步做什么」，且**只给一条**。给三条并列选项等于没给。

doctor 严格照做（它整份输出的最后就是一条命令）。但 `/job-setup` 的 Step 4——
**新用户第一条命令的最后一屏**——原来摆的是：

    **Try it out:**
    - Run `/job-scrape` to search for matching jobs right now
    - Run `/job-apply` with a job posting URL to see the full application workflow
    - Run `/job-setup --section search` later to update your search queries

三条并列。刚建完资料的人本来就不知道该干嘛，给三个选项等于让他自己排序，
而正确答案只有一个（先 `/job-scrape`，没有职位数据后面全是空的）。

顺带一提，那第二条还把 `/job-apply` 说成「see the full application workflow」——
它可不是演示，它会真的写文件、出 PDF、生成要发给雇主的话术。

## 判据

Step 4 的交接里，**唯一那条命令必须放在围栏代码块里**（和 doctor 的格式一致：
命令单独成块，一眼能抄），且块里只有一条命令。别的命令可以在正文里提，
但不能和它并列成「你挑一个」。
"""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SETUP = ROOT / "workflows" / "job-setup.md"
from tests._rule_sections import setup_handoff


def commands(text):
    fences = re.findall(r"(?ms)^[> \t]*```\w*\n(.*?)^[> \t]*```", text)
    return [s.strip(" >\t") for block in fences for s in block.splitlines() if s.strip(" >\t")]


class OneNextStepNotAMenu(unittest.TestCase):
    def test_doctor_offers_one_action_for_each_entry_state(self):
        import sys
        sys.path.insert(0, str(ROOT / "tools"))
        import doctor
        for state, action in (({}, "/job-setup"), ({"user": "gone", "user_missing": True}, "/job-user")):
            lines = doctor.next_step({}, {"in_repo": True, **state})
            self.assertEqual([s.split()[0] for s in lines if s.strip().startswith("/")], [action])

    def test_completed_setup_offers_one_copyable_command(self):
        text = SETUP.read_text(encoding="utf8")
        handoff = setup_handoff(text)
        self.assertEqual(commands(handoff), ["/job-auto"])
        closing = text[text.index(handoff):]
        self.assertNotRegex(closing, r"/job-apply\b")
        self.assertNotRegex(closing, r"(?i)see the full application workflow|体验一下")
        principles = closing[len(handoff):].replace("*", "")
        self.assertRegex(principles, r"(?:只给|仅给|只列|唯一|仅提供).{0,5}(?:一条|一个|下一步).{0,14}/job-auto")

    def test_inline_suggestions_do_not_hide_extra_actions(self):
        self.assertEqual(commands("> ```\n> /job-auto\n> ```\n另见 `/job-setup`"), ["/job-auto"])
        self.assertNotEqual(commands("```\n/job-auto\n/job-rank\n```"), ["/job-auto"])


if __name__ == "__main__":
    unittest.main()
