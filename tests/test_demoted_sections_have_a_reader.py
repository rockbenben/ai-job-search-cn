"""检查规则所在章节是否链接到可随仓库交付的说明。"""
import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# 用章节内实际消费的路径或命令识别读者。章节标题和链接显示名可以变。
SECTIONS = {
    "profile.example/candidate.md": "docs/why/profile-guards.md",
    "STAGE_NEEDS": "docs/why/profile-guards.md",
    "plain()": "docs/why/wording.md",
    "/job-setup --section": "docs/why/guidance.md",
    "/job-interview": "docs/why/spine.md",
    "workflows/INDEX.md": "workflows/INDEX.md",
    "/job-outcome followup": "docs/why/followup.md",
    "pdftotext": "workflows/reference/cdp-portals.md",
    "check_links.py": "docs/why/link-check.md",
    "seen_jobs.json": "docs/why/parallel-dispatch.md",
    "portal_budget.py": "docs/why/browser-gate.md",
    "gen_entries.py": "docs/tool-entries.md",
}


def _pointer_gaps(text: str) -> list[str]:
    sections = re.split(r"(?m)^#{2,3}\s+", text)[1:]
    links = [set(re.findall(r"(?:`|\]\()((?:docs|workflows)/[^\s`)]*\.md)(?=`|\))", body))
             for body in sections]
    return [key for key, dest in SECTIONS.items()
            if not any(key in body and dest in paths for body, paths in zip(sections, links))]


def _ignored(rel: str) -> bool:
    """git 会不会 ignore 这个路径。**不要求文件存在** —— 比的是规则。

    不在 git 仓库里（打包分发、tarball）时返回 False：那时无从判断，
    宁可报出来让人看一眼，也不要静默放行。
    """
    try:
        r = subprocess.run(["git", "check-ignore", "-q", rel],
                           cwd=ROOT, capture_output=True)
    except OSError:
        return False
    return r.returncode == 0


def _missing(dests: dict[str, str]) -> list[str]:
    """落点不存在或是空文件的条目。"""
    out = []
    for k, v in dests.items():
        p = ROOT / v
        if not p.is_file():
            out.append(f"{k} → {v}（没有这个文件）")
        elif p.stat().st_size == 0:
            out.append(f"{k} → {v}（文件是空的）")
    return out


def _gitignored(dests: dict[str, str]) -> list[str]:
    return sorted({v for v in dests.values() if _ignored(v)})


class DemotedSectionsHaveAReader(unittest.TestCase):
    def test_destinations_are_available(self):
        self.assertEqual(_missing(SECTIONS), [])
        self.assertEqual(_gitignored(SECTIONS), [])
        files = {p.relative_to(ROOT).as_posix() for p in (ROOT / "docs/why").glob("*.md")}
        self.assertFalse(files - set(SECTIONS.values()))

    def test_links_reach_their_readers(self):
        text = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
        self.assertEqual(_pointer_gaps(text), [])
        # Moving the link elsewhere preserves its count but breaks local discovery.
        dest = "`docs/why/profile-guards.md`"
        moved = text.replace(dest, "", 1) + "\n" + dest
        self.assertEqual(_pointer_gaps(moved), ["profile.example/candidate.md"])
        self.assertTrue(_pointer_gaps(text.replace(dest, "`docs/why/profile-guards.md.bak`")))

    def test_the_ignore_detector_can_fire(self):
        """`_ignored` 真的认得出被排除的路径。"""
        self.assertTrue(_ignored("docs/superpowers/specs/x.md"),
                        "docs/superpowers/ 没有被忽略？那这条测试的对照用例失效")
        self.assertFalse(_ignored("docs/tool-entries.md"))
        self.assertEqual(_gitignored({"x": "docs/superpowers/specs/x.md"}),
                         ["docs/superpowers/specs/x.md"])

    def test_the_landing_spot_detector_can_fire(self):
        self.assertEqual(_missing({"存在的": "docs/why/wording.md"}), [])
        self.assertEqual(len(_missing({"丢了": "docs/why/没有这个文件.md"})), 1)


if __name__ == "__main__":
    unittest.main()
