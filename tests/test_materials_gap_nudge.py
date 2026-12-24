"""名单头部的材料备得太少时，面板要说出来，并且给出那条能敲的命令。

## 为什么需要这条

实测：可以投的岗位 145 个，**前 20 里只有 2 个备好了材料**。而一份材料要走完整条
`/job-apply`（读 JD、查公司、起草、审稿、编译 PDF），不是点一下就有的。

于是面板处在一个很坏的状态：它给了你一份 145 行的名单，你挑中一个想投，
**却发现投不出去**——材料要现做，而做一份要几分钟到十几分钟。名单越长这件事越隐蔽，
因为它看起来「东西很多」。

## 三条边界

1. **必须给出命令，不能只报数字。** 这一页的通例是「每处引导都写出该敲的命令」——
   说「材料不够」而不说怎么补，等于把问题原样还给用户。
2. **命令要真的存在。** 面板打印 `/job-apply --top N`，`workflows/job-apply.md` 里就必须有
   这个参数的定义，否则用户照着敲，AI 只会当成一个不认识的输入。
   这一条是**跨文件**的：TSX 里改了数字、apply.md 忘了跟，两边不会互相报错。
3. **不许永远显示。** 名单本身不足 5 个的时候，「前 20 里只有 2 个有材料」是句废话；
   备齐之后它也该消失。一条永远在的提醒等于没有提醒
   （`test_web_copy.py::WarningsOnlyShowWhenThereIsSomethingToWarnAbout` 同一条原则）。

## 闸门那条为什么钉在这里

批量出材料最容易被写成「前 N 个全出」。那会把整条流程里最贵的一段
（每个岗一次公司调研 + 一次审稿 + 一次 Typst 编译）花在**读完 JD 之后发现不该投**
的岗上——而 `/job-apply` 第 1 步本来就会得出这个结论，实测过粗筛 76「强匹配」、
深评 62 的 14 分落差。所以闸门是这个批量模式存在的前提，不是可选优化，
它必须写在工作流里、并且被守住。
"""

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))

APP = ROOT / "web" / "src" / "App.tsx"
APPLY = ROOT / "workflows" / "job-apply.md"


def batch_section() -> str:
    text = APPLY.read_text(encoding="utf-8")
    block, = [b for b in re.split(r"(?m)^###\s+", text)
              if all(term in b for term in ("--top", "dupOf", "materials", "applied", "outreach.md"))]
    return block.replace("*", "").replace("`", "")


def app() -> str:
    return APP.read_text(encoding="utf-8")


class ThePanelNoticesAndSaysWhatToRun(unittest.TestCase):

    def test_the_threshold_is_named_not_inlined(self):
        """阈值要有名字。散落的魔法数字改一处漏一处。"""
        s = app()
        self.assertRegex(s, r"const TOP_N\s*=\s*\d+",
                         "没有 TOP_N —— 前多少个算「头部」得说出来")
        self.assertRegex(s, r"const MATERIALS_FLOOR\s*=\s*\d+",
                         "没有 MATERIALS_FLOOR —— 少于几个才提示得说出来")

    def test_it_prints_a_runnable_command(self):
        s = app()
        self.assertIn("/job-apply --top", s,
                      "只报了数字没给命令 —— 等于把问题原样还给用户")

    def test_the_command_uses_the_same_number_as_the_message(self):
        """句子里说「前 20 个」，命令却是 `--top 10`，用户照做会补不到他看到的那批。"""
        s = app()
        self.assertRegex(
            s, r"/job-apply --top \$\{TOP_N\}",
            "命令里的数字是写死的 —— 必须跟 TOP_N 同一个来源")

    def test_it_only_shows_when_it_has_something_to_say(self):
        s = app()
        self.assertRegex(
            s, r"const materialsThin\s*=",
            "没有触发条件 —— 提醒会一直挂在那儿")
        i = s.find("const materialsThin")
        seg = s[i:i + 300]
        self.assertIn("MATERIALS_FLOOR", seg, "触发条件没用上阈值")
        self.assertRegex(
            seg, r"\.size\s*>=\s*MATERIALS_FLOOR",
            "名单本身很短时也会提示 —— 只有 3 个可投的岗，"
            "「前 20 里只有 2 个有材料」是句废话")

    def test_the_count_comes_off_the_same_list_the_user_sees(self):
        """从 `sellable` 数，不另起一份过滤。两处各写一份判断，飘起来是必然的。"""
        s = app()
        i = s.find("const topReady")
        self.assertNotEqual(i, -1, "找不到 topReady")
        seg = s[i:i + 400]
        self.assertIn("sellable", seg,
                      "材料覆盖率不是从「可以投」那份名单数的 —— "
                      "会出现「名单里 20 个、提示说前 20 个」对不上的情况")


class TheCommandTheyAreToldToRunActuallyExists(unittest.TestCase):
    """跨文件：面板打印的参数，工作流里必须有定义。"""

    def test_apply_documents_the_flag(self):
        doc = APPLY.read_text(encoding="utf-8")
        self.assertIn("--top", doc,
                      "面板让用户敲 `/job-apply --top N`，而 apply.md 里没有这个参数")

    def test_apply_defines_the_gate(self):
        seg = batch_section()
        self.assertRegex(seg, r"\|[^|\n]*值得投[^|\n]*\|[^|\n]*开场白")
        self.assertRegex(seg, r"\|[^|\n]*可以考虑[^|\n]*\|[^|\n]*开场白.*投前必问")
        self.assertRegex(seg, r"\|[^|\n]*不建议[^|\n]*\|[^|\n]*停.*evaluation\.md.*seen_jobs\.json")

    def test_the_selection_reads_the_panels_own_snapshot(self):
        """选岗必须读面板那份快照，不能照着 `seen_jobs.json` 自己再筛一遍。

        散文口径实测第一次跑就漏了两类：同一个岗在一家公司挂 3 个价会被跑 3 遍；
        已有材料的目录名去过括号（`AI产品经理Marketing方向`），拿原始标题模糊匹配
        匹不上。这两件事导出器早就算对了（`dupOf` / `materials`），
        第二个实现只会飘。
        """
        seg = batch_section()
        self.assertIn("data.json", seg, "没说从面板快照选岗")
        for f in ("dupOf", "materials", "applied"):
            self.assertIn(f, seg, f"选岗没用上 `{f}` 这个字段")

    def test_the_batch_does_not_introduce_a_python_dependency(self):
        """`/job-apply` 不依赖 Python——README 与 SETUP 都这么承诺。

        读 `data.json` 只是读一个文件；**刷新**它才要 Python，而那是 `/job-dashboard`
        的事。这条钉住的是「别在 apply.md 里写 `python tools/...`」——
        实测这么写过一次，`test_python_dependency_is_stated_honestly` 当场红。
        """
        doc = APPLY.read_text(encoding="utf-8")
        self.assertNotRegex(doc, r"python\s+tools/",
                            "apply.md 里出现了 python 命令 —— "
                            "没装 Python 的人就用不了 /job-apply 了")

    def test_the_fallback_keeps_the_same_semantics(self):
        """没有快照时的兜底，四条语义一条都不能少。"""
        seg = batch_section()
        for w in ("跳过", "不建议", "skipped", "已有目录"):
            self.assertIn(w, seg, f"兜底口径没排除「{w}」那一类")
        self.assertRegex(seg, r"(?:公司不同|不同公司|跨公司)[^。]*(?:不|禁止|勿)[^。]*合并")

    def test_a_disappointing_verdict_is_not_a_stop_condition(self):
        block = batch_section()
        self.assertNotRegex(block, r"连续\s*\d+\s*个都?没过闸门[^。\n]*停")
        self.assertRegex(block, r"(?:结论|结果)[^。]*不理想[^。]*不[^。]*停")
        self.assertRegex(block, r"同一.*错误.*连续.*(?:2|两)\s*次")
        self.assertRegex(block, r"用户(?:喊|叫|要求|主动)?停")

    def test_the_batch_still_writes_the_join_key(self):
        """批量产出必须带「职位链接」——那是材料接回职位列表的唯一键。

        这一节写着 `outreach.md`（**只含开场白 + 缺口/必问**）。「只含」被照字面
        执行，头部三行就一起省了——实测批量跑完 14 个目录全缺这一行，
        库里明明有对应的岗，面板上却全部显示「没有材料」，自检报
        「14 份材料接不回职位列表」。**产出少一行 = 整批不上屏**，
        所以这一节必须自己说清楚，不能只靠 `06` 那份模板里有。
        """
        seg = batch_section()
        self.assertIn("职位链接", seg,
                      "批量这一节没提「职位链接」—— 「只含开场白」会被照字面执行，"
                      "省掉头部，材料就接不回职位列表了")


if __name__ == "__main__":
    unittest.main()
