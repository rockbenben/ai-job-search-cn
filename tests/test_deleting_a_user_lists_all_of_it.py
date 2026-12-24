# -*- coding: utf-8 -*-
"""删用户前那份「你会失去什么」，漏了它自己被指定要清的那几样。

`/job-user` 删用户是这个仓库破坏性最大的操作，它自己也这么写着。同意之前
要摆出会失去什么 —— 而那份清单只有四条：职位、投递记录、投递材料、
简历与求职信。

**而 `job-reset.md` 恰恰把这条命令写成了清掉其余那些的推荐做法**：

> 以下个人数据**不在本次重置范围内**，仍留在盘上：
> …`reports/` —— 已生成的总览页…`upskill/`、`gmail_sync/` —— 学习计划与邮件同步状态
> …`templates/active-cv.md`…
>
> 要连这些一起清掉，最干净的做法是删掉整个 `users/<你的用户名>/` 再跑 `/job-setup`
> （或用 `/job-user` 删除该用户后重建）。

**它指过去的命令，不列它指过去要清的东西。** 用户读到的是「删掉职位和投递记录」，
实际连简历审核报告（`reports/resume-audit-*.md`）和学习计划一起没了。

顺带第二处：那四个数原来是**手数**的（「读 `users/<名>/` 下的实际内容」）。
`doctor.py --user <名>` 报的正好就是这四项，零依赖、一行。同一条规矩
`job-outcome.md` 上已经立过（「该催哪几个 —— 用工具算，不要手算」），
而这里的静默错法更贵：**数少报了，他是按一个偏小的数点的头。**
"""
import re
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
USER = (ROOT / "workflows" / "job-user.md").read_text(encoding="utf-8")
RESET = (ROOT / "workflows" / "job-reset.md").read_text(encoding="utf-8")
AGENTS = (ROOT / "AGENTS.md").read_text(encoding="utf-8")


def _listing() -> str:
    block, = [s for s in re.split(r"(?m)^### ", USER)
              if "doctor.py --user" in s and "user_inventory.py --user" in s and "--check" not in s]
    return block


class TheListingCoversEverythingUnderTheUser(unittest.TestCase):
    def test_inventory_includes_all_losses_before_confirmation(self):
        import tempfile
        sys.path.insert(0, str(ROOT / "tools"))
        import user_inventory
        names = ("upskill/plan", "reports/audit", "gmail_sync/state", "templates/active-cv.md",
                 "profile/candidate.md", "profile/search-queries.md", "resume/main.typ",
                 "job_scraper/seen_jobs.json", "documents/applications/one/cv.pdf",
                 "job_search_tracker.csv", "unknown/nested/new")
        with tempfile.TemporaryDirectory() as d:
            root = Path(d).resolve()
            for name in names:
                path = root / "users/demo" / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"sample")
            self.assertEqual(user_inventory.preview(root, "demo")["files"], dict.fromkeys(names, 6))
        for word in ("学习计划", "简历审核报告", "version"):
            self.assertIn(word, _listing())


class TheCountsComeFromTheTool(unittest.TestCase):
    def test_it_runs_doctor(self):
        self.assertIn("python tools/doctor.py --user", _listing(),
                      "四个数还在手数")

    def test_review_includes_all_files(self):
        self.assertIn("全部文件", _listing())
        self.assertIn("无法恢复", _listing())

    def test_a_bad_user_never_reports_someone_elses_numbers(self):
        """**这才是要紧的那一条。** 删除清单拿这个数去让人点头 ——
        名字打错时若静默回落到活动用户，他会按**别人的数**同意删自己的目录。

        （第一版验的是「退出码非 0」，而自检**本来就任何状态都跑完再报**，
        那是拿别的工具的契约来要求它。它做对的是：明说这个用户不存在，
        且一个数都不报。）"""
        r = subprocess.run(
            [sys.executable, "-X", "utf8", str(ROOT / "tools" / "doctor.py"),
             "--user", "这个用户肯定不存在_zzz"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=90)
        out = (r.stdout or "") + (r.stderr or "")
        self.assertNotIn("Traceback", out)
        self.assertIn("不存在", out, "没说清这个用户不存在")
        self.assertNotIn("已抓", out, "报了别人的进度")

    def test_doctor_reports_the_four_numbers(self):
        p = ROOT / ".active_user"
        if not p.is_file():
            self.skipTest("没有活动用户")
        u = p.read_text(encoding="utf-8").strip()
        r = subprocess.run(
            [sys.executable, "-X", "utf8", str(ROOT / "tools" / "doctor.py"),
             "--user", u],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=90)
        line = next((ln for ln in (r.stdout or "").splitlines()
                     if "已抓" in ln), "")
        self.assertTrue(line, "自检没报那一行进度")
        for word in ("已抓", "已评", "已出材料", "投递记录"):
            with self.subTest(word=word):
                self.assertIn(word, line, f"自检那一行没有「{word}」")


class ItDoesNotWriteAThirdCopyOfTheEnumeration(unittest.TestCase):
    """`AGENTS.md` 那张枚举是唯一的解析来源，`job-reset.md` 已经有一份派生清单。
    这里再手写一份，三处迟早各长各的。"""

    def test_it_points_at_the_canonical_enumeration(self):
        seg = _listing()
        self.assertIn("AGENTS.md", seg)
        from tests._workflow_rules import rule
        users = rule(AGENTS, "users")
        self.assertTrue(users.splitlines()[0].strip() in seg or "users/<活动用户>/" in seg)

    def test_inventory_is_generated_for_the_requested_user(self):
        self.assertIn('user_inventory.py --user "<名>"', _listing())

    def test_the_canonical_enumeration_still_covers_them(self):
        """引它就得它真的全。`test_multiuser_paths` 盯完整性，这里只确认这几项在。"""
        from tests._workflow_rules import rule
        seg = rule(AGENTS, "users")
        for cat in ("upskill/", "reports/", "gmail_sync/", "templates/active-cv.md"):
            with self.subTest(cat=cat):
                self.assertIn(cat, seg, f"权威枚举里没有 {cat}")


class TheOtherSideOfTheCrossReferenceIsIntact(unittest.TestCase):
    """`job-reset.md` 那句「最干净的做法是用 /job-user 删除该用户」是这条的前提。"""

    def test_reset_still_points_here(self):
        self.assertRegex(RESET, r"/job-user[^。]*删除[^。]*重建[^。]*/job-user --remove <名>")

    def test_reset_still_enumerates_what_it_leaves_behind(self):
        paragraph, = [p for p in RESET.split("\n\n") if "`keep`" in p and "gmail_sync/" in p]
        for cat in ("reports/", "upskill/", "gmail_sync/"):
            self.assertIn(cat, paragraph)
        self.assertRegex(paragraph, r"不在[^。]*重置|保留")

    def test_confirmation_precedes_version_check_and_clearing_the_pointer(self):
        confirmation, = [s for s in re.split(r"(?m)^### ", USER) if "删除 <名>" in s]
        self.assertRegex(confirmation, r"回复[^。]*删除 <名>[^。]*取消")
        self.assertRegex(confirmation, r"只[^。]*名字[^。]*取消")
        execute, = [s for s in re.split(r"(?m)^### ", USER) if "--check" in s]
        self.assertLess(USER.index(_listing()), USER.index(confirmation))
        self.assertLess(USER.index(confirmation), USER.index(execute))
        self.assertRegex(execute, r"核对失败[^。]*停止[^。]*确认")
        self.assertRegex(execute, r"唯一[^。]*用户[^。]*\.active_user[^。]*清空")

    def test_confirmed_inventory_is_invalid_after_changes(self):
        import tempfile
        import contextlib
        import io
        from unittest.mock import patch
        sys.path.insert(0, str(ROOT / "tools"))
        import user_inventory as inventory

        with tempfile.TemporaryDirectory() as tmp, patch.object(inventory, "ROOT", Path(tmp).resolve()):
            target = inventory.ROOT / "users/demo"
            target.mkdir(parents=True)
            version = inventory.preview(inventory.ROOT, "demo")["version"]
            args = ["--user", "demo", "--check", version]
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(inventory.main(args), 0)
            (target / "new.txt").write_text("data", encoding="utf8")
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as failure:
                inventory.main(args)
            self.assertEqual(failure.exception.code, 2)
            self.assertTrue((target / "new.txt").is_file())


if __name__ == "__main__":
    unittest.main()
