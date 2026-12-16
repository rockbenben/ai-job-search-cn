"""编译共享模板的唯一示例，并检查参考文档没有教过期列表写法。"""

import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOC = ROOT / "workflows" / "reference" / "05-cv-templates.md"
TEMPLATE = ROOT / "resume" / "template.typ"


def typst_available() -> bool:
    return shutil.which("typst") is not None


def doc_example() -> str:
    return (ROOT / "resume/example.typ").read_text(encoding="utf-8")


class TheDocumentedUsageStillWorks(unittest.TestCase):

    def test_example_uses_template(self):
        example = doc_example()
        self.assertIn('#import "template.typ"', example)
        self.assertIn("resume.with", example)
        self.assertIn("#entry(", example)

    def test_the_template_exists(self):
        self.assertTrue(TEMPLATE.is_file(), f"{TEMPLATE} 不在")

    def test_the_example_compiles_against_the_current_template(self):
        if not typst_available():
            self.skipTest("本机没装 typst（软依赖）")
        with tempfile.TemporaryDirectory() as d:
            dd = Path(d)
            shutil.copy(TEMPLATE, dd / "template.typ")
            (dd / "main.typ").write_text(doc_example(), encoding="utf-8")
            r = subprocess.run(
                ["typst", "compile", str(dd / "main.typ"), str(dd / "out.pdf")],
                capture_output=True, text=True, encoding="utf-8", errors="replace")
            self.assertEqual(
                r.returncode, 0,
                "共享示例无法使用当前简历模板编译：" + (r.stderr or "")[:1200])
            self.assertTrue((dd / "out.pdf").is_file(), "编译报成功却没有产出 PDF")

    def test_the_doc_does_not_teach_the_old_bullet_syntax(self):
        """模板改用原生列表之后，别再教「`·` 开头是普通文本」。

        这条单独钉，因为它**编译得过**——手写 `· 文字` 是合法 Typst，
        只是续行不悬挂缩进。编译检查抓不到它，只有明写规则才拦得住。
        """
        uses_native_list = "set list(" in TEMPLATE.read_text(encoding="utf-8")
        if not uses_native_list:
            self.skipTest("模板不再用原生列表了，这条规则要重新讨论")
        # ⚠️ 只看**指令行**，不看引用块。
        #
        # 第一版扫全文，当场自己撞自己：修正说明里必须引用旧写法当反例
        # （「本条原来写的是相反的说法——『`·` 开头的行是普通文本』——那是模板
        # 改用原生 list 之前的事」），断言把这段解释判成了违规。
        # 「断言撞上解释自己的文字」是这个仓库反复出现的形状，解法一律是把判据
        # 收到结构上：这里是「引用块（`>` 开头）里的话不算指令」。
        lines = [l for l in DOC.read_text(encoding="utf-8").splitlines()
                 if not l.lstrip().startswith(">")]
        text = "\n".join(lines)
        for stale in ("`·` 开头的行是普通文本", "避免 Typst 列表的默认缩进"):
            with self.subTest(stale=stale):
                self.assertNotIn(
                    stale, text,
                    f"文档还在教旧写法（「{stale}」），而模板用的是原生列表——"
                    "\n手写 `· 文字` 的续行会顶格，超过一行的要点会被扫读成两条。")


if __name__ == "__main__":
    unittest.main()
