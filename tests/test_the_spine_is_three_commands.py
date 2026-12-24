# -*- coding: utf-8 -*-
"""Validate the daily route across the guide, panel, and planner."""

import re
import unittest
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT / "tools"))

import jsx
from tests._workflow_rules import daily_diagram, manual_delivery, rule

README = (ROOT / "README.md").read_text(encoding="utf-8")
AGENTS = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
COMMANDBOOK = (ROOT / "web" / "src" / "components"
               / "CommandBook.tsx").read_text(encoding="utf-8")
APP_TSX = (ROOT / "web" / "src" / "App.tsx").read_text(encoding="utf-8")

#: 这条脊梁本身。改它就得改两份文档里的那个数——下面那条断言会盯着。
SPINE = ("/job-setup", "/job-auto", "/job-outcome")

#: 中文数词。脊梁不会长到需要第六个。
CN_NUM = {1: "一", 2: "两", 3: "三", 4: "四", 5: "五"}

def counts(text):
    numbers = {v: k for k, v in CN_NUM.items()}
    numbers["二"] = 2
    return [int(s) if s.isdigit() else numbers[s]
            for s in re.findall(r"([一二两三四五]|\d+)\s*(?:条|个|步)", text)]


def route(text):
    diagram = daily_diagram(text)
    commands = re.findall(r"/job-[a-z-]+", diagram)
    between = diagram.partition("/job-auto")[2].partition("/job-outcome")[0]
    return tuple(commands), manual_delivery(between)


class TheSpineIsStated(unittest.TestCase):
    def test_agents_names_the_spine(self):
        self.assertEqual(route(AGENTS), (SPINE, True))
        import _entries
        self.assertTrue({s[1:] for s in SPINE}.issubset(_entries.generated_names()))

    def test_the_spine_says_the_human_step(self):
        diagram = daily_diagram(AGENTS)
        bad = diagram.replace(diagram.partition("/job-auto")[2].partition("/job-outcome")[0],
                              "\n默认自动发送\n")
        self.assertFalse(route(AGENTS.replace(diagram, bad))[1])
        self.assertNotEqual(route(AGENTS.replace(diagram, diagram.replace("/job-auto", "/job-rank")))[0], SPINE)
        renamed = re.sub(r"(?m)^## .+$", "## 引导", AGENTS)
        self.assertEqual(route(renamed), (SPINE, True))

    def test_readme_no_longer_teaches_the_dead_step(self):
        """README 不能再把 /job-rank 当成新用户必敲的一步。"""
        for m in re.finditer(r"^.*`/job-scrape`\s*(?:→|->)\s*`/job-rank`.*$",
                             README, re.M):
            self.assertTrue(m.group(0).lstrip().startswith(">"),
                            f"旧三步路径还活着：{m.group(0).strip()[:70]}")

    def test_readme_leads_with_auto(self):
        self.assertIn("/job-auto", README)
        first = README.index("/job-auto")
        rank = README.find("/job-rank")
        self.assertTrue(rank == -1 or first < rank,
                        "README 里 /job-rank 出现得比 /job-auto 还早，新用户会先学到旧路")


class TheDocsAgreeOnTheNumber(unittest.TestCase):
    def test_counts_match_the_actual_steps(self):
        intro = rule(AGENTS, "daily").partition("```")[0]
        readme = [line for line in README.splitlines() if re.search(r"日常|常用|每天", line)]
        for source in (intro, "\n".join(readme)):
            with self.subTest(source=source):
                declared = counts(source)
                self.assertTrue(declared)
                self.assertEqual(set(declared), {len(SPINE)})

    def test_heading_counts_cannot_contradict_the_diagram(self):
        heading, = [s.splitlines()[0] for s in re.split(r"(?m)^## ", AGENTS)
                    if daily_diagram(AGENTS) in s]
        for n in counts(heading):
            self.assertEqual(n, len(SPINE))
        self.assertEqual(counts("常用 3 条，旧版两条"), [3, 2])
        self.assertEqual(counts("日常三步"), [3])

    def test_readme_actually_teaches_all_three(self):
        """光说「三条」不算数——README 的快速开始表里三条都得出现。

        实测就是这么漏的：README 说了两条、表里也只有两行，`/job-outcome`
        只在功能列表里露过面，新用户照着快速开始走完根本不会去记那一笔。
        """
        self.assertEqual(_readme_daily_commands(README), list(SPINE),
                         "快速开始要按顺序各介绍一次三条日常命令")
        self.assertTrue(manual_delivery(_quick_start(README)))

    def test_table_headers_and_argument_examples_can_change(self):
        changed = README.replace("| 日常命令 |", "| 输入的命令 |")
        changed = changed.replace("/job-outcome <公司>", "/job-outcome [公司]")
        self.assertEqual(_readme_daily_commands(changed), list(SPINE))

    def test_mentions_in_descriptions_cannot_replace_command_rows(self):
        for command in SPINE:
            with self.subTest(command=command):
                lines = README.splitlines()
                changed = "\n".join(line for line in lines
                                    if not line.startswith(f"| `{command}"))
                changed = changed.replace("| 会得到什么 |", f"| 说明 `{command}` |")
                self.assertNotEqual(_readme_daily_commands(changed), list(SPINE))

    def test_duplicate_or_reordered_commands_are_rejected(self):
        row = next(line for line in README.splitlines()
                   if line.startswith("| `/job-setup`"))
        duplicate = README.replace(row, row + "\n" + row, 1)
        self.assertNotEqual(_readme_daily_commands(duplicate), list(SPINE))
        swapped = README.replace("`/job-setup`", "`/job-swap`")
        swapped = swapped.replace("`/job-auto`", "`/job-setup`")
        swapped = swapped.replace("`/job-swap`", "`/job-auto`")
        self.assertNotEqual(_readme_daily_commands(swapped), list(SPINE))


def _quick_start(text):
    blocks = re.split(r"(?m)^## ", text)
    matches = [s for s in blocks if re.search(r"(?m)^\|\s*`/job-setup`\s*\|", s)]
    return matches[0] if len(matches) == 1 else ""


def _readme_daily_commands(text: str) -> list[str]:
    quick = _quick_start(text)
    candidates = []
    for table in re.findall(r"^\|[^\n]*(?:\n\|[^\n]*)*", quick, re.M):
        commands = []
        for line in table.splitlines():
            for cell in line.strip("|").split("|"):
                match = re.fullmatch(r"`(/job-[a-z-]+)(?:[ \t]+[^`]*)?`", cell.strip())
                if match:
                    commands.append(match.group(1))
        if set(commands).intersection(SPINE):
            candidates.append(commands)
    if len(candidates) != 1:
        return []
    return candidates[0]


class ThePanelSpineAgreesToo(unittest.TestCase):
    def test_panel_commands_exclude_comments_and_preserve_order(self):
        block = jsx.between(COMMANDBOOK, "cmdbook-spine", "{!spineOnly")
        rendered = re.sub(r"\{/\*.*?\*/\}", "", block, flags=re.S)
        self.assertEqual(re.findall(r"<Cmd>(/job-[a-z-]+)</Cmd>", rendered), list(SPINE))
        self.assertTrue(manual_delivery(rendered.split("/job-auto")[1].split("/job-outcome")[0]))
        kicker, = re.findall(r'className="kicker">([^<]+)', rendered)
        self.assertEqual(counts(kicker), [len(SPINE)])

    def test_spine_is_styled_and_any_documented_count_is_current(self):
        css = (ROOT / "web/src/theme/cockpit.css").read_text(encoding="utf-8")
        self.assertRegex(css, r"(?m)^\.cmdbook-spine\s*\{[^}]+\}")
        for comment in re.findall(r"/\*([^*]*)\*/\s*(?=\.cmdbook-spine\s*\{)", css):
            prefix = re.split(r"[。；，]", comment)[0]
            for n in counts(prefix):
                self.assertEqual(n, len(SPINE))

    def test_first_run_visible_and_accessible_counts_agree(self):
        self.assertIn(jsx.FIRSTRUN, APP_TSX)
        block = jsx.firstrun(APP_TSX)
        self.assertRegex(block, r"<CommandBook\b[^>]*\bspineOnly\b")
        label, = re.findall(r'<section[^>]*className="firstrun"[^>]*aria-label="([^"]+)"', block)
        title, = re.findall(r'className="firstrun-h">([^<]+)', block)
        for value in (label, title):
            self.assertEqual(counts(value), [len(SPINE)])


class AutoRunsUntilItCannot(unittest.TestCase):
    """auto 不给 target 就该跑到挖不动，而不是攒够 5 个收工。"""

    def test_default_and_explicit_target_produce_different_plans(self):
        import auto_progress as auto
        jobs = [dict(id=str(i), verdict="值得投", evaluationSaved=True, materials={"chat": "x"},
                     outreachFields=["chat"]) for i in range(8)]
        search = auto.round_progress([], {}, [])
        default = auto.next_step(auto.progress(jobs), search, materials=True)
        capped = auto.next_step(auto.progress(jobs, target=5), search, materials=True)
        self.assertEqual((default["action"], default["target_met"]), ("scrape", None))
        self.assertEqual((capped["action"], capped["reason"]), ("finish", "target"))

    def test_the_loop_honours_it(self):
        auto = (ROOT / "workflows/job-auto.md").read_text(encoding="utf-8")
        self.assertRegex(auto, r"(?m)^/job-auto\s+#[^\n]*(?:不设目标|无上限|不限)")
        row, = [line for line in auto.splitlines() if line.startswith("| review_materials |")]
        self.assertRegex(row, r"(?:没给|未指定|省略).*--target.*(?:不生效|跳过|不限制)")
        self.assertNotRegex(auto, r"(?m)^(?!>).*默认.*SHORTLIST_FLOOR|^(?!>).*SHORTLIST_FLOOR.*默认")


class NoWorkflowStillTeachesTheDeadStep(unittest.TestCase):
    """那个死步骤 README 改了，**工作流里没跟**（2026-09-01 实测）。

    `job-notion-sync.md` Step 2 同步集为空时印的是
    「先跑 `/job-scrape` 和 `/job-rank`」—— 一句话里两个错：

    1. **给了两条命令。** `AGENTS.md`「每一处引导都要写出该敲的命令」立着
       「一条引导对应**一条**命令 —— 给两条以上，用户就要先做一次选择，
       那正是引导要替他省掉的那一步」。
    2. **第二条是空转。** `/job-scrape` 抓完自动评分（它自己的 Step 5.5），
       正是本文件开头那段说的那个错。

    `test_readme_no_longer_teaches_the_dead_step` 只扫 README ——
    同一句话换个文件就活了下来。判据从「README 里没有」扩到
    「**任何印给用户的引导里都没有**」。

    引用块（`>` 开头）不算：那是记录「原来错在哪」的地方，
    不写下来下一轮就会再犯一次。
    """

    #: 一句引导里串起两条斜杠命令。分隔词只认这几个 —— 命令**清单**
    #: （「`/job-setup`、`/job-scrape`、`/job-rank`」）是列举不是引导，
    #: 顿号不进这张表，否则 README 那三处清单会被误伤。
    CHAINED = re.compile(
        r"跑\s*`?(/job-[a-z-]+)`?\s*(?:和|然后|，然后|再)\s*`?(/job-[a-z-]+)")

    def _prose_lines(self):
        """所有工作流 + 三份入口文档的**正文**行（剥掉 `>` 引用）。"""
        files = sorted((ROOT / "workflows").glob("*.md")) + [
            ROOT / "README.md", ROOT / "AGENTS.md", ROOT / "SETUP.md"]
        for f in files:
            for i, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
                if line.lstrip().startswith(">"):
                    continue
                yield f.name, i, line

    def test_the_scan_sees_something(self):
        """**先证明扫描不是空的。** 行数为零时下面那条永远绿。"""
        sources = {name for name, _, line in self._prose_lines() if line.strip()}
        expected = {f.name for f in (ROOT / "workflows").glob("*.md")}
        self.assertTrue(expected)
        self.assertEqual(sources, expected | {"AGENTS.md", "README.md", "SETUP.md"})

    def test_no_guidance_chains_two_commands(self):
        bad = [f"{n}:{i}  {l.strip()[:90]}"
               for n, i, l in self._prose_lines() if self.CHAINED.search(l)]
        self.assertEqual(
            bad, [],
            "这几处在一句引导里给了两条命令（`AGENTS.md`「一条引导对应一条命令」）："
            + repr(bad))

    def test_the_detector_can_fail(self):
        """变异：那句话回来时要抓得到，而命令清单不误伤。"""
        self.assertTrue(self.CHAINED.search("先跑 `/job-scrape` 和 `/job-rank`"))
        self.assertTrue(self.CHAINED.search("跑 /job-setup 然后 /job-auto"))
        self.assertIsNone(self.CHAINED.search(
            "主线那一行的命令：`/job-setup`、`/job-scrape`、`/job-rank`、`/job-apply`"))


if __name__ == "__main__":
    unittest.main()
