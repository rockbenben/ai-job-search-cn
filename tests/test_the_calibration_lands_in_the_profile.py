# -*- coding: utf-8 -*-
"""`/job-outcome` 说校准会并进 `04-job-evaluation.md` —— 而没有任何一处会写它。

三处这么写：

    第 6 行    「`/job-setup` 的路线 A 会来挖它，用来校准 `04-job-evaluation.md`」
    Step 5     「跑一次 `/job-setup`（路线 A）把它们并进评估标准」
    Step 5     「不要自己往 `04-job-evaluation.md` … 里写任何东西。那次合并归路线 A 管」

而路线 A 自己明写着**不改它**：

> 写进 `profile/candidate.md`，**带上日期** ——匹配信号记在「求职偏好」下，
> 重复被拒的模式记在「明确排除」下。**不要改 `04-job-evaluation.md`**，
> 那是纯框架的打分标准，不是数据文件。

全仓扫过（2026-08-23）：**04 到处都是只读的，没有任何一处会写它。**

## 为什么这不只是措辞

禁令本身是对的（谁都不该写 04），错的是它给的理由：「那次合并归路线 A 管」——
而路线 A 拒绝做那次合并。更要紧的是用户那一头：他被告知「并进评估标准」，
回头去看 `04-job-evaluation.md` 一个字没动，会以为这条校准根本没跑。
**真正的落点是 `candidate.md`**，而那也正是打分时会被读到的地方
（硬门取值、明确排除、求职偏好）。

这是跨命令交接扫查的第三例：`job-reset → /job-user`（不列要清的东西）、
`job-gmail-sync → /job-outcome`（冲突没落点）、这一条（指错落点）。
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = (ROOT / "workflows" / "job-outcome.md").read_text(encoding="utf-8")
SETUP = (ROOT / "workflows" / "job-setup.md").read_text(encoding="utf-8")
GMAIL = (ROOT / "workflows" / "job-gmail-sync.md").read_text(encoding="utf-8")


from tests._rule_sections import raw_section, plain


class Calibration(unittest.TestCase):
    def test_only_closed_archives_trigger_the_count_threshold(self):
        import sys
        from tempfile import TemporaryDirectory
        sys.path.insert(0, str(ROOT / "tools"))
        from followups import archive_summary
        with TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            for i, status in enumerate(("in_progress", "invalid", "rejected", "hired", "no response")):
                folder = base / str(i)
                folder.mkdir()
                (folder / "job-outcome.md").write_text(
                    f"**状态：** {status}\n## 备注\n**状态：** hired\n", encoding="utf8")
                result = archive_summary(base)
                self.assertEqual(result["closed"], [str(j) for j in range(2, i + 1)])
                self.assertEqual(result["unknown"], ["1"] if i else [])
                self.assertEqual(result["suggest_setup"], i == 4)

    def test_archive_and_outcome_have_the_same_destination_and_consent(self):
        handoff = raw_section(OUT, "followups.py --archives", "suggest_setup", "STAR")
        intro = plain(OUT.split("\n## ", 1)[0])
        setup = raw_section(SETUP, "documents/applications/", "posting.md", "求职偏好", "明确排除")
        for text in (intro, plain(handoff), plain(setup)):
            self.assertRegex(text, r"(?:写入|写进|存入|保存到).{0,8}profile/candidate\.md")
            self.assertRegex(text, r"(?:不是|不要|禁止|不得|不可).{0,12}04-job-evaluation\.md")
            self.assertNotRegex(text, r"(?:写入|写进|并进|更新)\s*04-job-evaluation\.md")
        for text in (plain(handoff), plain(setup)):
            self.assertRegex(text, r"(?:面试|约到面|offer).{0,32}匹配")
            self.assertRegex(text, r"(?:两|2)次.{0,18}(?:被拒|拒绝).{0,20}排除")
            self.assertIn("求职偏好", text)
            self.assertIn("明确排除", text)
        self.assertRegex(plain(handoff), r"/job-setup.{0,12}路线 A.{0,12}确认后.{0,8}写")
        self.assertRegex(plain(handoff), r"suggest_setup.{0,15}(?:三|3).{0,8}结案")
        archive = raw_section(SETUP, "applications/", "job-outcome.md", "in_progress")
        self.assertRegex(plain(archive), r"(?:跳过|排除|忽略).{0,5}in_progress")
        self.assertIn("job-outcome.md", setup)

    def test_user_facing_offer_and_mail_do_not_retarget_the_framework(self):
        block = raw_section(OUT, "followups.py --archives", "suggest_setup")
        quoted = plain(" ".join(line for line in block.splitlines() if line.lstrip().startswith(">")))
        self.assertRegex(quoted, r"/job-setup.{0,25}(?:资料|档案)")
        self.assertIn("STAR", quoted)
        self.assertNotRegex(quoted, r"评估标准|04-job-evaluation")
        mail = plain(raw_section(GMAIL, "/job-setup", "/job-outcome", "校准"))
        self.assertNotIn("04-job-evaluation", mail)
        self.assertRegex(mail, r"/job-setup.{0,12}路线 A")
        self.assertRegex(mail, r"(?:不要|禁止|不得|不).{0,12}(?:复制|重复|另写)")


if __name__ == "__main__":
    unittest.main()
