"""核对工作流实际调用与 SETUP.md 的 Python 用途表，保留无 Python 的建档路径。"""


import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

CALL = re.compile(r"python tools/[a-z_]+\.py")


def commands_needing_python() -> set:
    """哪些工作流会调 Python 工具。**现扫，不写死清单。**"""
    out = set()
    for p in (ROOT / "workflows").glob("*.md"):
        if CALL.search(p.read_text(encoding="utf-8")):
            out.add(p.stem)
    return out


def python_uses(doc: Path) -> str:
    """完整用途清单集中在安装指南的 Python 小节。"""
    text = doc.read_text(encoding="utf-8")
    start = text.index("### Python 用途")
    return text[start:].split("\n### ", 1)[0]


class ThePythonRowNamesEveryCommandThatUsesIt(unittest.TestCase):

    DOCS = ("SETUP.md",)

    def test_the_scan_finds_callers(self):
        """控制用例：真扫到了调 Python 的工作流。"""
        cmds = commands_needing_python()
        self.assertGreaterEqual(
            len(cmds), 4,
            f"只扫到 {sorted(cmds)} 在调 python tools/——判据大概失效了")

    def test_readme_links_to_the_complete_python_uses(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("(SETUP.md#python-用途)", readme)
        self.assertIn("Python 3.10+", python_uses(ROOT / "SETUP.md"))

    def test_every_caller_is_named_in_the_row(self):
        """逐项核对工作流调用者，完整清单漏掉命令就失败。"""
        cmds = commands_needing_python()
        bad = []
        for name in self.DOCS:
            row = python_uses(ROOT / name)
            documented = set(re.findall(r"/job-[a-z-]+", row))
            for c in sorted(cmds):
                if f"/{c}" not in documented:
                    bad.append(f"{name}: 没提 `/{c}`")
        self.assertEqual(
            bad, [],
            "这些命令会调 Python 工具，依赖表却没说：\n  " + "\n  ".join(bad)
            + "\n用户照表跳过 Python，走到流程中途才撞上「跑 `python tools/…`」——"
            "\n而那时他已经投入了。少说不等于没有。"
            + f"\n实际在调的：{sorted(cmds)}")

    def test_python_stays_optional_for_the_core_two(self):
        """建档及搜索诊断都有无 Python 路径。"""
        cmds = commands_needing_python()
        with self.subTest(cmd="job-apply"):
            self.assertNotIn(
                "job-apply", cmds,
                "`/job-apply` 现在也要 Python 了——那 Python 就是必装项，"
                "两份文档的表都要改口径，不能再写「强烈建议」")

        def calls(name: str) -> set:
            text = (ROOT / "workflows" / f"{name}.md").read_text(encoding="utf-8")
            return set(CALL.findall(text))

        with self.subTest(cmd="job-setup"):
            self.assertEqual(
                calls("job-setup"),
                {"python tools/query_yield.py", "python tools/gap_split.py",
                 "python tools/setup_user.py"},
                "建档的可选工具有变化，请核对 SETUP.md 和无 Python 时的路径")
        with self.subTest(cmd="job-apply calls"):
            self.assertEqual(
                calls("job-apply"), set(),
                "`/job-apply` 正文里出现了 `python tools/…` 的调用")


if __name__ == "__main__":
    unittest.main()
