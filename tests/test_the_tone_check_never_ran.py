# -*- coding: utf-8 -*-
"""自检说这一项「影响面试准备」，而它其实每次出材料都在静默失效。

`profile/behavioral.md` 在自检的需求表里**只挂在「面试准备」那一档**
（`STAGE_NEEDS["interview"]["warn"]`）。而 `job-apply.md` 有**三处**在用它：

    Step 1   「行为/文化参考」
    Step 3   审稿者的**语域检查** —— 稿子的口吻是不是这个人自然的说话方式
    Step 4   语气修订

## 后果不是说错一句话，是用户按它给的信息做了个合理的决定

手上 0 个面试 → 那当然先不填。而那三处检查从此静默跳过。

实测活动用户 2026-08-24（这份文件一直是占位符）：

    话术总数                        243 份
    **全部是在没有语域检查下写出来的**  243 份
    深评里说了规定那句降级说明的      57/270（21%）
    话术里说了的                    **0/237**

`job-apply.md`「`behavioral.md` 未填时：降级，不中止」写着要「在评估输出与最终
呈现里**各写一句**」。一半执行了两成，另一半一次都没有。

## 2026-08-26：另一半开始生效了

那一天出的第一份材料（阿里云 · 无影 AI 应用产品经理）在 `outreach.md` 的自检里
写了那一句。下面那条断言因此**翻了个方向**：原来钉的是「一份都没有」——它记录的是
当时那个 bug；现在钉「至少有一份」，守的是修好之后别再退回去。

原话留在上面不动：那是这一节存在的理由，删了就没人知道这条断言在防什么。

## 三处一起改

- **挂对档**：`behavioral.md` 从 `interview` 挪到 `apply`（最早真正消费它的那一步）。
  只挂一档就够 —— 填一次两边都有，列两档会在自检里报两遍（`soft` 那段不去重）。
- **给一条轻路**：此前它没有单节入口，自检只能报整跑 `/job-setup`。
  为一份可选文件重做全部资料，没人会做。Section 6 本来就同时写
  `## 行为特质` 与 `profile/behavioral.md`，只是 `--section` 表里没给它名字。
- **那行提醒要带命令**：它告诉用户少了什么，却不告诉他敲什么
  （`AGENTS.md`「每一处引导都要写出该敲的命令」对它同样成立）。
"""
import pathlib
import re
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import doctor  # noqa: E402

SETUP = (ROOT / "workflows" / "job-setup.md").read_text(encoding="utf-8")
APPLY = (ROOT / "workflows" / "job-apply.md").read_text(encoding="utf-8")


def flat(s: str) -> str:
    s = " ".join(re.sub(r"^\s*(?:>|#:?)\s?", "", s, flags=re.M).split())
    return re.sub(r"(?<=[一-鿿，。；：、（）「」])"
                  r" +(?=[一-鿿，。；：、（）「」])", "", s)


def warns(stage):
    return [n for f, n in doctor.STAGE_NEEDS[stage]["warn"]]


class ItIsNeededAtTheStageThatUsesIt(unittest.TestCase):
    def test_it_is_listed_under_apply(self):
        self.assertIn(("behavioral.md", None), doctor.STAGE_NEEDS["apply"]["warn"])

    def test_it_is_no_longer_only_an_interview_thing(self):
        """挂错档的代价不是说错一句话 —— 用户按它给的信息合理地推迟了。"""
        self.assertNotIn(("behavioral.md", None),
                         doctor.STAGE_NEEDS["interview"]["warn"])

    def test_it_is_listed_exactly_once(self):
        """列两档会在自检里报两遍（`soft` 那段按步拼串，不去重）。"""
        n = sum(1 for st in doctor.STAGE_NEEDS.values()
                for f, _ in st["warn"] + st["block"] if f == "behavioral.md")
        self.assertEqual(n, 1)

    def test_the_interview_half_survives(self):
        """`candidate.md` 的「行为特质」那一节仍归面试准备 —— 别一起挪走。"""
        self.assertIn(("candidate.md", "行为特质"),
                      doctor.STAGE_NEEDS["interview"]["warn"])

    def test_it_stays_a_warn_not_a_block(self):
        """它是可选输入。挡人等于把「降级，不中止」那条规则反过来了。"""
        for st in doctor.STAGE_NEEDS.values():
            for f, _ in st["block"]:
                with self.subTest(f=f):
                    self.assertNotEqual(f, "behavioral.md")

    def test_apply_really_uses_it_three_ways(self):
        body = tone_policy()
        for step, use in ((1, "文化"), (3, "语域|口吻"), (4, "语气|语调")):
            with self.subTest(step=step):
                self.assertRegex(body, rf"第\s*{step}\s*步[^。]{{0,20}}(?:{use})")


def tone_policy():
    blocks = re.split(r"(?m)^###\s+", APPLY)
    block, = [b for b in blocks if "behavioral.md" in b and "[PROFILE_TYPE]" in b]
    return flat(block).replace("*", "")


class ThereIsALightWayToFillIt(unittest.TestCase):
    def test_warn_maps_to_a_real_section_with_an_invitation(self):
        label = doctor.FILE_LABEL["behavioral.md"]
        key = doctor.SECTION_OF[label]
        self.assertEqual(key, "behavioral")
        number, = re.findall(rf"\|\s*`{key}`\s*\|\s*Section (\d+)\s*\|", SETUP)
        self.assertEqual(number, "6")
        section, = re.findall(rf"(?ms)^### Section {number}\b(.*?)(?=^### )", SETUP)
        self.assertIn("profile/behavioral.md", section)
        self.assertIn(doctor.fix_for([label]), section)
        self.assertIn("/job-apply", section)
        self.assertRegex(section, "语域|语气|口吻")
        self.assertRegex(section, "跳过|略过|照常|不阻塞")


class TheWarningCarriesACommand(unittest.TestCase):
    def setUp(self):
        import shutil
        import tempfile
        from unittest.mock import patch
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = pathlib.Path(tmp.name)
        (root / "AGENTS.md").touch()
        (root / "workflows").mkdir()
        shutil.copytree(ROOT / "profile.example", root / "profile.example")
        self.profile = root / "users/demo/profile"
        self.profile.mkdir(parents=True)
        for file in ("search-queries.md", "interview-star.md", "candidate.md"):
            (self.profile / file).write_text("已填写", encoding="utf-8")
        self.template = root / "profile.example/behavioral.md"
        self.enterContext(patch.object(doctor, "ROOT", root))

    def report(self):
        import io
        from contextlib import redirect_stdout
        with redirect_stdout(io.StringIO()) as stdout:
            state = doctor.check_repo("demo")
        return state["gaps"]["apply"], stdout.getvalue()

    def test_missing_placeholder_and_filled_have_distinct_outputs(self):
        label = doctor.FILE_LABEL["behavioral.md"]
        command = doctor.fix_for([label])
        self.assertEqual(command, "/job-setup --section behavioral")
        for value in (None, self.template.read_text(encoding="utf-8"), "倾向书面沟通"):
            if value is not None:
                (self.profile / "behavioral.md").write_text(value, encoding="utf-8")
            gaps, output = self.report()
            self.assertFalse(gaps["block"])
            missing = value != "倾向书面沟通"
            self.assertEqual(gaps["warn"], [label] if missing else [])
            self.assertEqual(output.count(command), int(missing))
            if missing:
                self.assertIn(label, output)

    def test_blocked_stage_does_not_offer_an_optional_fix(self):
        (self.profile / "candidate.md").write_text(
            "## 明确的能力边界\n- [YOUR_HARD_GAP_1]\n", encoding="utf-8")
        gaps, output = self.report()
        self.assertTrue(gaps["block"])
        self.assertIn("行为特质", gaps["warn"])
        self.assertNotIn("--section behavioral", output)


class TheDegradationRuleItselfIsIntact(unittest.TestCase):
    def test_missing_tone_never_stops_apply_or_fabricates_a_review(self):
        policy = tone_policy()
        self.assertRegex(policy, r"可选|非必需")
        self.assertRegex(policy, r"(?:跳过|略过)[^。]*检查")
        self.assertRegex(policy, r"不(?:中止|要.*停|阻塞)")
        self.assertRegex(policy, r"(?:绝不|禁止|不得)[^。]*\[PROFILE_TYPE\][^。]*推断")
        self.assertRegex(policy, r"(?:绝不|禁止|不得)[^。]*语域[^。]*通过")
        self.assertRegex(policy, r"评估[^。]*最终[^。]*(?:各|分别|均)")


class TheSignalItLeansOnIsReal(unittest.TestCase):
    """现算：这份文件真的还是占位符，而话术真的一份都没说过那句降级说明。"""

    def _user(self):
        p = ROOT / ".active_user"
        if not p.is_file():
            self.skipTest("没有活动用户")
        return ROOT / "users" / p.read_text(encoding="utf-8").strip()

    def test_an_unfilled_file_really_is_detectable(self):
        """**验的是「占位符认得出来」，不是「他还没填」。**

        第一版写成「还没填就 `assertTrue(True)`」—— 那是个恒真断言，
        `test_no_assertion_is_dead_on_arrival` 当场逮到。他填不填是他的事，
        这条该守的是：这份文件里的占位符长什么样、还认不认得出来。
        认不出来时上游那条降级判据就会静默失效（`job-apply.md` 那一节的原话是
        「仍是占位符（或文件不存在）→ 跳过所有依赖它的检查」），
        材料照出、口吻没人核。

        ⚠️ 这里**不写成「某文件的『某节』」那个形状** ——
        `test_cross_references_resolve` 会按那个形状去核小节名，
        而这句引的是节里的一行，不是节名（第一版就这么写，`git add` 之后
        当场报断链：解析器只扫已跟踪文件，加进版本库那一刻才照出来）。
        """
        u = self._user()
        f = u / "profile" / "behavioral.md"
        if not f.is_file():
            self.skipTest("这位用户还没有这份文件")
        tpl = ROOT / "profile.example" / "behavioral.md"
        if not tpl.is_file():
            self.skipTest("模板不在，比不出占位符长什么样")
        marks = set(re.findall(r"\[[A-Z_]{3,}\]", tpl.read_text(encoding="utf-8")))
        self.assertTrue(marks, "模板里一个占位符都没有 —— 那条降级判据没有依据了")
        left = {m for m in marks if m in f.read_text(encoding="utf-8")}
        if not left:
            self.skipTest("他已经填完了 —— 这一节的前提不再成立，是好事")
        self.assertLessEqual(
            len(left), len(marks),
            "用户文件里的占位符比模板还多？两份对不上，判据会误判")

    def test_the_outreach_files_say_it_too(self):
        """规则的另一半：话术里也要写那句降级说明，不能只写在深评里。

        这条 2026-08-26 翻了方向。原来断言 `said == 0`，记录的是当天那个 bug
        （`job-apply.md` 0.5 要求「在评估输出与最终呈现里**各写一句**」，
        而话术那一半 237 份一次都没写）。那天出的第一份材料写了，
        断言跟着改成「至少有一份」——从记录 bug 变成守住修复。
        """
        u = self._user()
        apps = u / "documents" / "applications"
        if not apps.is_dir():
            self.skipTest("还没有话术")
        outs = list(apps.glob("*/outreach.md"))
        if len(outs) < 20:
            self.skipTest("话术太少，比不出来")
        said = sum(1 for f in outs
                   if "behavioral" in f.read_text(encoding="utf-8", errors="replace"))
        self.assertGreater(
            said, 0,
            f"{len(outs)} 份话术里一份都没写那句降级说明 —— "
            "`job-apply.md` 0.5 要求「在评估输出与最终呈现里各写一句」，"
            "话术那一半又静默失效了")


if __name__ == "__main__":
    unittest.main()
