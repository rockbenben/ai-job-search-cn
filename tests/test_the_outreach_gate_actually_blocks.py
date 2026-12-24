# -*- coding: utf-8 -*-
"""落盘前那道话术闸门，真的拦得住。

`/job-auto` 2026-09-02 起每批写完盘跑一条 `python tools/check_outreach.py`。
它存在的理由是**自检拦不住**：那天 129 + 24 份踩线的产出，全都带着自检小节、
逐条打着勾（其中一份写着「无 JD 原文照抄（引用那半句是刻意的，且加了引号）✓」）。

所以这条测试要钉两头：

1. **踩线的必须退出码 1** —— 闸门不放行；
2. **干净的必须退出码 0** —— 收窄错了会把合规的一起拦下，那样闸门第二天就会被绕过。

外加一条覆盖检查：**工作流里真的写着这条命令**。工具存在而没人跑，
正是这个仓库反复栽的那件事（判据在 `check_outreach.py` 的模块 docstring 里）。
"""
import pathlib
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
TOOL = ROOT / "tools" / "check_outreach.py"

CLEAN = """# t

## 打招呼开场白（≤200 字）

您好，我做的就是把模型能力变成普通人用得顺手的交互，开源作品累计 1 万+ stars。
方便聊聊吗？

## 邮件

**主题**：应聘 X

您好，我做过 A 和 B，成果都在公开仓库里。
"""

#: 一段同时踩好几类的开场白。**每一类都要是文档里逐字列过的反例**，
#: 自己编一个「看起来不对」的句子测不出规则有没有在执行。
DIRTY = CLEAN.replace(
    "您好，我做的就是把模型能力变成普通人用得顺手的交互，开源作品累计 1 万+ stars。",
    "您好，看到您写「不要求系统级工程能力」——我这三年就是这么做产品的："
    "一年 40 个开源项目。想问下期望薪资怎么谈？")


def _run(*args, stdin=None):
    return subprocess.run(
        [sys.executable, str(TOOL), *args], input=stdin,
        capture_output=True, text=True, encoding="utf-8", cwd=str(ROOT))


class TheGateBlocksWhatItShould(unittest.TestCase):
    def _file(self, d, text):
        p = pathlib.Path(d) / "outreach.md"
        p.write_text(text, encoding="utf-8")
        return p

    def test_a_clean_one_passes(self):
        with tempfile.TemporaryDirectory() as d:
            r = _run(str(self._file(d, CLEAN)))
        self.assertEqual(r.returncode, 0, f"合规的被拦下了：\n{r.stdout}{r.stderr}")

    def test_a_dirty_one_is_blocked(self):
        with tempfile.TemporaryDirectory() as d:
            r = _run(str(self._file(d, DIRTY)))
        self.assertEqual(r.returncode, 1, "踩线的放过去了 —— 闸门等于不存在")

    def test_it_names_every_class_it_found(self):
        """只说「有问题」没用 —— 要说出是哪一句、踩了哪一类，人才改得动。"""
        with tempfile.TemporaryDirectory() as d:
            r = _run(str(self._file(d, DIRTY)))
        for cat in ("先谈钱", "复述职位描述", "拿年头自证"):
            with self.subTest(cat=cat):
                self.assertIn(cat, r.stdout)

    def test_stdin_works_before_anything_is_written(self):
        """起草到一半就能查 —— 不然只能等写完盘再返工。"""
        r = _run("--stdin", stdin="您好，这件事是我这三年一直在做的事。")
        self.assertEqual(r.returncode, 1)
        self.assertIn("拿年头自证", r.stdout)

    def test_the_hint_names_a_command_you_can_actually_type(self):
        """`AGENTS.md`「每一处引导都要写出该敲的命令」。

        `--stdin` 那条路上文件列表是空的，直接拼进去会印出一条尾巴空着的命令 ——
        指了个方向，没给能敲的东西。
        """
        r = _run("--stdin", stdin="您好，这件事是我这三年一直在做的事。")
        line = [ln for ln in r.stdout.splitlines()
                if ln.strip().startswith("python tools/check_outreach.py")]
        self.assertTrue(line, "报错了却没给出重跑的命令")
        self.assertNotEqual(line[0].strip(), "python tools/check_outreach.py",
                            "命令尾巴是空的，敲下去查不了任何东西")

    def test_a_missing_file_is_reported_not_silently_passed(self):
        r = _run(str(ROOT / "tools" / "没有这个文件.md"))
        self.assertEqual(r.returncode, 1, "文件不存在却算通过 —— 那是静默放行")


class ScanningNothingIsNotPassing(unittest.TestCase):
    """扫了个空却印 ✓ —— 这是这个仓库反复栽的那一类。

    `_named_section` 走 `_strip_wordcount`，它会剥掉整段 `> 引用块`
    （那层兜底是防「照模板抄的人把引用符号一起粘给 HR」）。而 `06` 的
    「产出格式」明文规定话术小节里不许写成 `> 引用块` —— 一旦写成了，
    剥完什么都不剩，检查器查的是空字符串。

    实测 2026-09-02：全库 1 节这样，而那一节里真躺着一处「拿年头自证」。
    **闸门对它印的是 ✓。**
    """

    QUOTED = """# t

## 打招呼开场白

您好，我做过 A 和 B，开源作品累计 1 万+ stars。详细的经历在简历里，期待您的回复。

## 邮件

**正文**

> 您好，
>
> 这件事是我这三年一直在做的事，所以想先聊聊。前一条我做过不少，
> 后一条要补。我做过 A 和 B，成果都在公开仓库里，方便的话您看一下。
"""

    def test_a_body_written_as_a_quote_block_is_reported(self):
        with tempfile.TemporaryDirectory() as d:
            f = pathlib.Path(d) / "outreach.md"
            f.write_text(self.QUOTED, encoding="utf-8")
            r = _run(str(f))
        self.assertEqual(r.returncode, 1,
                         "整段写成引用块 → 检查器扫了个空，却算通过了")
        self.assertIn("剥完只剩", r.stdout)

    def test_the_same_body_without_the_quote_marks_is_caught_properly(self):
        """去掉 `> ` 之后，藏在里面那句必须被认出来 —— 否则上一条只是
        换了个理由报错，真正的规则仍然没在查。"""
        import re as _re
        plain = _re.sub(r"(?m)^>\s?", "", self.QUOTED)
        with tempfile.TemporaryDirectory() as d:
            f = pathlib.Path(d) / "outreach.md"
            f.write_text(plain, encoding="utf-8")
            r = _run(str(f))
        self.assertEqual(r.returncode, 1)
        self.assertIn("拿年头自证", r.stdout)
        self.assertNotIn("剥完只剩", r.stdout, "去掉引用符号后不该再报空扫")

    def test_a_short_section_is_not_falsely_reported(self):
        """判据有个 30 字下限 —— 「无」「同上」这类短节不该被当成空扫。"""
        short = "# t\n\n## 打招呼开场白\n\n您好，我做过 A。详细的经历在简历里，期待您的回复。\n\n## 求职信\n\n无\n"
        with tempfile.TemporaryDirectory() as d:
            f = pathlib.Path(d) / "outreach.md"
            f.write_text(short, encoding="utf-8")
            r = _run(str(f))
        self.assertEqual(r.returncode, 0, f"短节被误报了：\n{r.stdout}")


class TheWorkflowActuallyRunsIt(unittest.TestCase):
    AUTO = (ROOT / "workflows" / "job-auto.md").read_text(encoding="utf-8")
    APPLY = (ROOT / "workflows" / "job-apply.md").read_text(encoding="utf-8")

    def test_batch_gate_precedes_writeback_and_shares_the_section_scope(self):
        import re
        section, = re.finditer(r"(?m)^([ \t]*)python tools/audit_pipeline\.py --sections (.*)$", self.AUTO)
        check, = re.finditer(r"(?m)^([ \t]*)python tools/check_outreach\.py (.*)$", self.AUTO)
        end, = re.finditer(r"(?m)^([ \t]*)python tools/writeback\.py --apply", self.AUTO)
        self.assertLess(section.start(), check.start())
        self.assertLess(check.start(), end.start())
        self.assertEqual(section.group(1), check.group(1))
        self.assertGreater(len(check.group(1)), len(end.group(1)))
        for command in (section, check):
            self.assertRegex(command.group(2), r"(?:这|本|当)批")
        self.assertRegex(self.AUTO[check.end():end.start()], r"非零[^。\n]*(?:重跑|重查|复查)")

    def test_single_job_reviews_before_saving_and_points_to_batch_guard(self):
        import re
        self.assertNotRegex(self.APPLY, r"python\s+tools/check_outreach")
        sections = re.split(r"(?m)^###\s", self.APPLY)
        seg, = [s for s in sections if "06-outreach-templates.md" in s
                and "03-writing-style.md" in s and "/job-auto" in s]
        self.assertRegex(seg, r"(?:写盘|落盘|保存)(?:之)?前")
        self.assertRegex(seg, r"每批[^。]*逐份[^。]*检查")
        self.assertRegex(seg, r"(?:不依赖|无需|不需要)\s*Python")
        self.assertRegex(seg, r"(?:单岗|单个岗位)[^。]*(?:一眼|人工|自己|自行)")

    def test_the_tool_ships(self):
        """新工具忘了 `git add` 是静默故障 —— 本机全绿，发出去是坏的。
        （`tests/test_cross_references_resolve.py` 也钉这一条，这里钉的是这个工具。）"""
        import subprocess
        r = subprocess.run(["git", "ls-files", "--error-unmatch",
                            "tools/check_outreach.py"],
                           capture_output=True, text=True, cwd=str(ROOT))
        self.assertEqual(r.returncode, 0, "tools/check_outreach.py 还没进版本库")


if __name__ == "__main__":
    unittest.main()
