# -*- coding: utf-8 -*-
"""`/job-expand` 会把四个空目录扫一遍，然后给你一份每行都写着「跳过」的报告。

实测活动用户 2026-08-23：

    documents/cv/            0 个文件
    documents/linkedin/      0 个文件
    documents/diplomas/      0 个文件
    documents/references/    0 个文件
    documents/applications/  838 个文件   ← **有意不扫**（工具自己写的，读回去是自己抄自己）
    candidate.md 里的 URL     0 个

Step 0 的守卫只查 `candidate.md` 在不在、填完没有 —— 这两条他都过。于是命令
一路往下：读两份资料、扫四个空目录、找不到链接可抓，最后在 Step 6 的报告里
留一句「哪些是缺失、空的」。**用户读完还得自己倒推该做什么。**

而「该做什么」是有明确答案的：`documents/README.md` 有一整张表写着放什么、
放哪个子目录。只是**没有任何地方把用户送到那儿** —— doctor 没有、面板没有、
这条命令自己也没有（它假定文件已经在了）。

所以在 Step 1 开头拦一道：全空就现在说，并说清放什么放哪儿。
**只拦「全空」** —— 部分为空是正常的（很多人没有领英导出），照常跑，
空的那几个在 Step 6 如实写一句。
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXPAND = (ROOT / "workflows" / "job-expand.md").read_text(encoding="utf-8")
DOCS = (ROOT / "documents" / "README.md").read_text(encoding="utf-8")


def _seg() -> str:
    section, = [s for s in re.split(r"(?m)^## ", EXPAND) if "has_links" in s and "profile_expand.py" in s]
    return re.split(r"(?m)^### ", section, maxsplit=1)[0]


class ItChecksBeforeItScans(unittest.TestCase):
    def test_check_before_scanning_sources(self):
        self.assertRegex(_seg(), r"目录[^。]*空[^。]*has_links[^。]*假")
        inventory, = re.finditer(r"(?m)^python tools/profile_expand\.py[ \t]*$", EXPAND)
        sources, = re.finditer(r"(?m)^### [^\n]*documents/cv/", EXPAND)
        self.assertLess(inventory.end(), sources.start())

    def test_it_gives_a_runnable_check(self):
        seg = _seg()
        self.assertIn("python tools/profile_expand.py", seg)

    def test_it_names_all_four_directories(self):
        seg = _seg()
        for d in ("cv", "linkedin", "diplomas", "references"):
            with self.subTest(d=d):
                self.assertIn(d, seg)

    def test_partial_sources_are_detected_without_creating_directories(self):
        import sys
        import tempfile
        sys.path.insert(0, str(ROOT / "tools"))
        import profile_expand
        with tempfile.TemporaryDirectory() as d:
            base = Path(d).resolve()
            self.assertEqual(profile_expand.sources(base), [])
            self.assertFalse((base / "documents").exists())
            folder = base / "documents/cv"
            folder.mkdir(parents=True)
            (folder / "test.txt").write_bytes(b"sample")
            self.assertEqual(profile_expand.sources(base), [["cv/test.txt"]])
        self.assertIn("has_links", _seg())


class ItTellsHimWhatToPutWhere(unittest.TestCase):
    def test_empty_input_is_actionable(self):
        self.assertRegex(_seg(), r"(?:准备|补)[^。]*(?:再跑|重跑|执行)[^。]*/job-expand")

    def test_directory_guidance_and_online_resume_export(self):
        self.assertRegex(_seg(), r"cv/[^。\n]*简历[^。\n]*在线简历[^。\n]*导出")
        self.assertRegex(_seg(), r"diplomas/[^。\n]*学位证")
        self.assertRegex(_seg(), r"链接[^。]*(?:不用|无需)[^。]*文件")

    def test_it_points_at_the_readme_instead_of_copying_the_table(self):
        """那张表的正本在 `documents/README.md`。抄过来两处就会各长各的。"""
        seg = _seg()
        self.assertIn("documents/README.md", seg, "没指向正本")
        rows = re.findall(r"^\s*\|", seg, re.M)
        self.assertEqual(rows, [], "把那张表抄过来了")

    def test_only_supported_sources_are_read_and_duplicates_collapse(self):
        import sys
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        with patch.object(sys, "path", [str(ROOT / "tools"), *sys.path]):
            import profile_expand
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            for kind in ("cv", "linkedin", "diplomas", "references", "postings", "applications"):
                folder = root / "documents" / kind
                folder.mkdir(parents=True)
                (folder / "example.txt").write_text(kind, encoding="utf8")
            (root / "documents/cv/copy.txt").write_text("linkedin", encoding="utf8")
            self.assertCountEqual([sorted(g) for g in profile_expand.sources(root)],
                                  [["cv/example.txt"], ["cv/copy.txt", "linkedin/example.txt"],
                                   ["diplomas/example.txt"], ["references/example.txt"]])
        seg = _seg().replace("*", "")
        self.assertRegex(seg, r"部分[^。]*空[^。]*继续[^。]*跳过")
        self.assertRegex(seg, r"不(?:建|创建)目录")
        self.assertRegex(seg, r"applications/[^。\n]*(?:工具|自动)[^。\n]*投递材料")
        self.assertRegex(seg, r"postings/[^。\n]*第三方[^。\n]*职位描述")

    def test_the_readme_still_has_the_table(self):
        self.assertIn("| 子目录 | 放什么 |", DOCS)
        for d in ("`cv/`", "`linkedin/`", "`diplomas/`"):
            with self.subTest(d=d):
                self.assertIn(d, DOCS)

    def test_the_readme_still_says_where_the_directory_lives(self):
        """它不在仓库根，在 `users/<你的名字>/` 下 —— 拦下来那句话要指对地方。"""
        self.assertIn("users/<你的名字>/documents/", DOCS)
        self.assertIn("users/<你的名字>/documents/", _seg())

    def test_step0_guard_is_untouched(self):
        """Step 0 查的是资料在不在，这一步查的是素材在不在 —— 两道门，别合并。"""
        guard, = [s for s in re.split(r"(?m)^## ", EXPAND) if "doctor.profile_gaps" in s]
        self.assertIn("profile/candidate.md", guard)
        self.assertLess(EXPAND.index(guard), EXPAND.index(_seg()))


class EverySubdirIsEitherScannedOrExplained(unittest.TestCase):
    """`documents/` 下的每一个目录，要么扫、要么**写明为什么不扫**。

    上面那条 `test_it_names_all_four_directories` 写死了四个名字 ——
    也就是说**加第七个目录时它不会红**：新目录既不在那四个里，也不在
    「有意不扫」那两条里，于是无声无息地被漏掉，而 Step 1 的 `ls` 也不会带上它。

    这个仓库为同一形状交过三次学费（`documents/` 那六个子目录）：
    `/job-setup` 建的时候只建了一个、`/job-reset` 删的时候只删五个、
    `/job-reset` 给用户看的预览又只报五个。**枚举写在几处，就会各漏各的。**

    所以判据从文档抽，不写死：正本是 `documents/README.md` 那张表
    （`job-reset.md` 也点名照它写全）。

    顺带记一处 2026-09-02 改掉的：`AGENTS.md` 索引里给这条命令的说明原来是
    「扫 `documents/` 下你放的**全部文件**」—— 而 `postings/` 恰恰是「你放的」，
    却有意不扫。索引第三、四列同时是**面板上那份帮助**，那句话对用户是个假承诺。
    """

    def _declared(self) -> list:
        """`documents/README.md` 那张表里列的目录名（正本）。"""
        t = (ROOT / "documents" / "README.md").read_text(encoding="utf-8")
        return [m for m in re.findall(r"^\|\s*`([a-z]+)/`\s*\|", t, re.M)]

    def test_the_source_of_truth_still_lists_them(self):
        """控制用例：抽得到那张表，否则下面那条对着空气跑。"""
        got = self._declared()
        self.assertGreaterEqual(
            len(got), 5, f"从 documents/README.md 只抽到 {got} —— 表的写法改了？")

    def _preamble(self) -> str:
        return _seg()

    def test_each_one_is_scanned_or_excluded(self):
        seg = self._preamble()
        missing = [d for d in self._declared() if d not in seg]
        self.assertEqual(
            missing, [],
            f"`documents/` 下这些目录 Step 1 既没说扫、也没说为什么不扫：{missing}"
            " —— 加一个新目录而这里不提，它就被无声地漏掉了")

    def test_the_index_does_not_overpromise(self):
        """索引不许说「全部文件」—— 有两个目录是**有意不扫**的。
        （索引表正本在 workflows/INDEX.md，2026-09-29 从 AGENTS.md 搬过去。）"""
        ag = (ROOT / "workflows" / "INDEX.md").read_text(encoding="utf-8")
        i = ag.index("`workflows/job-expand.md`")
        row = ag[i:ag.index("\n", i)]
        self.assertNotIn(
            "全部文件", row,
            "索引又承诺「扫 documents/ 下你放的全部文件」了 —— "
            "而 postings/ 正是他放的，却有意不扫")


if __name__ == "__main__":
    unittest.main()
