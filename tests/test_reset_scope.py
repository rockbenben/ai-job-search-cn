"""`/job-reset` 的范围必须说清楚——沉默地留下姓名手机号是这条命令最大的风险。

## 两个问题

**① 范围小是对的，不说清楚是错的。** `AGENTS.md` 的个人数据枚举有 11 类，
`/job-reset profile` 只覆盖 `profile/` 这 1 类。留下的里面最要紧的是
`resume/main.typ`——它**内联着姓名、手机号、邮箱**；`reports/` 里的面板 HTML
则嵌着全部职位与评分的快照。

用户看到「重置个人数据」完成，会合理地以为清干净了。范围不该扩大（多数时候他
只想重填资料、不想丢掉几百个已抓职位），但**必须把没清的列出来**，否则给的是
一个假的安心。

**② 那段 `rm` 用的是裸相对路径。** 个人数据在 `users/<活动用户>/` 下，可仓库根
**也有**一个 `documents/`——那是共享框架目录，里面只有 `README.md` 和各子目录的
`.gitkeep`。在仓库根照抄执行，结果是把 `.gitkeep` 删掉（目录结构随之从版本库
消失），而用户真正的投递材料一个都没删：**该删的没删，不该删的删了。**
"""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RESET = ROOT / "workflows" / "job-reset.md"
AGENTS = ROOT / "AGENTS.md"


class PlanCase(unittest.TestCase):
    def preview(self, names, scope):
        import sys
        import tempfile
        sys.path.insert(0, str(ROOT / "tools"))
        import reset_plan
        with tempfile.TemporaryDirectory() as d:
            base = Path(d).resolve()
            for name in names:
                (base / name).parent.mkdir(parents=True, exist_ok=True)
                (base / name).touch()
            data = reset_plan.plan(base, scope)
            self.assertTrue(all((base / name).exists() for name in names))
            return data


class ResetDisclosesWhatItDoesNotClear(PlanCase):

    def test_templates_are_previewed_or_disclosed(self):
        names = ["profile/" + f.name for f in (ROOT / "profile.example").glob("*.md")]
        self.assertIn("profile/candidate.md", names)
        data = self.preview(names, "profile")
        self.assertCountEqual(data["replace"] + data["keep"], names)
        self.assertIn("profile/hr-answers.md", data["keep"])
        self.assertIn("profile/candidate.md", data["replace"])

    def test_it_lists_the_untouched_personal_data(self):
        t = RESET.read_text(encoding="utf-8")
        self.assertIn("不在本次重置范围内", t,
                      "/job-reset 没有列出它**不清**的个人数据——用户会以为清干净了")

    def test_the_resume_pii_warning_is_explicit(self):
        """这条最关键：简历里有姓名手机号邮箱，而 /job-reset profile 不碰它。"""
        t = RESET.read_text(encoding="utf-8")
        seg = t[t.index("不在本次重置范围内"):]

        self.assertIn("resume/main.typ", seg)
        for w in ("姓名", "手机号", "邮箱"):
            self.assertIn(w, seg, f"没点明简历里还留着{w}")

    def test_it_offers_the_clean_slate_path(self):
        """只说「没清」不够，要给出真想清干净时该怎么做。"""
        t = RESET.read_text(encoding="utf-8")
        self.assertRegex(t, r"删掉整个 `users/",
                         "没告诉用户彻底清干净的做法")

    def test_every_enumerated_path_is_either_cleared_or_disclosed(self):
        """控制测试：AGENTS.md 每加一类个人数据，这里要么清、要么披露。

        少了这条，以后新增一个存个人数据的目录，`/job-reset` 会**静默地**漏掉它。
        """
        t = AGENTS.read_text(encoding="utf-8")
        seg = t[t.index("`profile/…`、`job_scraper/…`"):t.index("时，**一律解析为")]
        paths = [p for p in re.findall(r"`([^`]+)`", seg)]
        self.assertTrue(paths)
        files = [p.replace("…", "sample") for p in paths]
        self.assertCountEqual(self.preview(files, "all")["keep"], files)


class ResetDeletesEverySubdirSetupCreates(PlanCase):
    def _created(self) -> list:
        import sys
        sys.path.insert(0, str(ROOT / "tools"))
        import setup_user
        return list(setup_user.FOLDERS)

    def test_setup_still_enumerates_them(self):
        self.assertEqual(set(self._created()), {
            "cv", "linkedin", "diplomas", "references", "postings", "applications"})

    def test_preview_and_removal_cover_every_setup_folder(self):
        names = ["documents/" + k + "/nested/example" for k in self._created()]
        for scope in ("all", "documents", "profile"):
            data = self.preview(names, scope)
            self.assertCountEqual(data["remove"], [] if scope == "profile" else names)
        text = RESET.read_text(encoding="utf-8")
        self.assertIn("仅逐个删除 `remove`", text)
        self.assertLess(text.index("确认重置"), text.index("--check"))


class DestructiveCommandsAreUserScoped(unittest.TestCase):
    """删数据的命令，路径必须写全 `users/<活动用户>/`。"""

    def test_rm_block_is_not_bare_relative(self):
        t = RESET.read_text(encoding="utf-8")
        block = re.search(r"```bash\n(.*?)```", t, re.S)
        self.assertIsNotNone(block, "reset.md 里找不到那段 bash")
        body = block.group(1)
        for line in body.splitlines():
            s = line.strip()
            if not s.startswith("rm"):
                continue
            with self.subTest(line=s):
                self.assertNotRegex(
                    s, r"rm\s+(-\w+\s+)*documents/",
                    "裸相对路径 documents/ —— 在仓库根执行会删掉共享框架的 .gitkeep，"
                    "而用户真正的材料一个都没删")

    def test_it_warns_about_the_shared_documents_dir(self):
        t = RESET.read_text(encoding="utf-8")
        self.assertIn("共享框架目录", t,
                      "没说明仓库根也有一个 documents/，照抄裸路径会删错地方")

    def test_repo_root_documents_really_is_shared(self):
        """这条测试的前提得成立：仓库根的 documents/ 确实是共享的、只有占位文件。"""
        d = ROOT / "documents"
        if not d.is_dir():
            self.skipTest("仓库根没有 documents/")
        real = [p for p in d.rglob("*")
                if p.is_file() and p.name not in (".gitkeep", "README.md")]
        self.assertEqual(real, [],
                         f"仓库根的 documents/ 里出现了非占位文件，个人数据可能落错了地方：{real}")


if __name__ == "__main__":
    unittest.main()
