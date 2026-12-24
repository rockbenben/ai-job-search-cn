# -*- coding: utf-8 -*-
"""归档目录**不能靠名字找**，链接才是钥匙。

归档叫 `documents/applications/<公司>_<岗位>/`，而三条命令
（`/job-interview`、`/job-cv`、`/job-outcome` 自己）都按这个模式去拼路径。
可那个名字**不是按规则生成的**：

    岗位名里的斜杠、括号、副标题落到文件名上就得改
        「上海-AI高级产品经理（AI提效/AI落地）」→「…（AI提效_AI落地）」
    公司名还常被手动加注（「<某公司>」→「<某公司>（两贴同岗）」、
    工商全称后面手动补上通用叫法）

实测活动用户 2026-08-22：

    85 条投递里，按名字找得到归档的      55
    按 `source` 链接找得到的           **85**（全部）

链接这条路是满的：284 份 `posting.md` 每一份都带着标签链接。所以这条规矩不是在
补窟窿，是**把一个已经成立的惯例写死**——它现在只活在执行者的习惯里。

> **这几个数第一版是错的（75 份缺链接 / 链接只找得到 62 条）。**
> 猎聘的岗位页有三种路径（`/a/` 猎头职位、`/job/` 企业直招、`/lptjob/`），
> 我量的时候只认了 `/a/`，静默漏掉四成。**判据里的正则少认一种形态，
> 得出的结论会反过来。**
`build_dashboard.find_applications` 的注释早就记着同一件事的代价：
「少写一行，整个投递目录就接不上职位：材料消失、硬性条件消失，**且无声**。」
"""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = (ROOT / "workflows" / "job-outcome.md").read_text(encoding="utf-8")
ITV = (ROOT / "workflows" / "job-interview.md").read_text(encoding="utf-8")
CV = (ROOT / "workflows" / "job-cv.md").read_text(encoding="utf-8")


class TheLinkIsWrittenIntoTheArchive(unittest.TestCase):
    def test_posting_must_carry_the_source_url(self):
        """没有这一行，往后新建的归档还是接不上。"""
        self.assertRegex(OUT, r"第一行必须是\s*`原始链接：",
                         "job-outcome 没要求把岗位链接写进 posting.md")

    def test_existing_archives_get_the_line_backfilled(self):
        """存量那 75 份缺链接的不补，这条规矩只对未来生效。"""
        self.assertRegex(OUT, r"缺这一行的.{0,12}补上",
                         "没说已有归档要补这一行")

    def test_the_label_matches_what_the_parser_reads(self):
        """写入端的标签必须在读取端认得的那几个里，否则写了也读不到。"""
        import re
        import sys
        import tempfile
        sys.path.insert(0, str(ROOT / "tools"))
        import _cli
        from followups import archive_index
        label, = re.findall(r"`(原始链接[：:])<url>`", OUT)
        with tempfile.TemporaryDirectory() as td:
            apps = Path(td).resolve()
            expected = {}
            for idx, route in enumerate(("a", "job", "lptjob", "job")):
                url = f"https://www.liepin.com/{route}/123456.shtml"
                folder = apps / f"同名岗位_{idx}"
                folder.mkdir()
                # 即使另一个链接也在文件头，仍以明确标注的链接为准。
                (folder / "posting.md").write_text(
                    f"参考 https://example.org/unrelated\n{label}{url}#ref\n", encoding="utf8")
                expected.setdefault(_cli.norm_url(url), []).append(folder.name)
            (apps / "同名岗位").mkdir()
            self.assertEqual(len(expected), 3)
            self.assertEqual(archive_index(apps), expected)


class TheUrlShapesAreAllKnown(unittest.TestCase):
    """猎聘的岗位页有三种路径，只认一种的判据会静默漏掉四成。

    实测 2026-08-22 全库 2232 个猎聘岗：`/a/` 1360、`/job/` 868、`/lptjob/` 4。
    `/a/` 是猎头职位、`/job/` 是企业直招（`liepin-search` CLI 的 `helpers.ts`
    写着这条对应）。**我上一轮量归档链接时只认了 `/a/`，于是得出「75 份没有链接」
    ——真值是 0。** 判据里的正则少认一种形态，结论会反过来。

    顺带验过一件事：这两种路径下的 id **没有一个重合**（2232 条、2231 个不同 id、
    0 个 id 出现在两种路径下）——它们是不同的岗，不是同一个岗的两个别名，
    所以不存在 `check_scheme_twins` 那种孪生问题。
    """

    def test_the_cli_documents_both_shapes(self):
        h = (ROOT / ".agents" / "skills" / "liepin-search" / "cli" / "src"
             / "helpers.ts").read_text(encoding="utf-8")
        for shape in ("/job/", "/a/"):
            with self.subTest(shape=shape):
                self.assertIn(shape, h, f"CLI 里不再记着 {shape} 这种路径了")

    def test_the_workflow_warns_about_the_narrow_regex(self):
        """这个坑要留在原地 —— 下一个量归档链接的人还会踩。"""
        line, = [s for s in OUT.splitlines() if "/lptjob/" in s]
        for route in ("/a/", "/job/", "/lptjob/"):
            self.assertIn(route, line)
        self.assertRegex(line, r"(?:仅|只).{0,15}(?:漏|不全)")

    def test_consumers_lookup_by_link_and_refuse_approximate_names(self):
        for name, text in (("interview", ITV), ("cv", CV)):
            with self.subTest(workflow=name):
                self.assertIn("source", text)
                self.assertRegex(text, r"(?:别|不|禁止).{0,12}(?:相近|近似|相似).{0,6}目录")
        self.assertRegex(ITV, r"(?:别|不|禁止).{0,10}公司_岗位.{0,8}拼路径")
        self.assertRegex(OUT, r"目录名.{0,8}(?:不|非).{0,12}链接|优先.{0,5}链接")
        self.assertRegex(OUT, r"链接冲突.{0,8}核实.{0,6}(?:别|不)覆盖")


if __name__ == "__main__":
    unittest.main()
