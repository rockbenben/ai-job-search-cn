# -*- coding: utf-8 -*-
"""反问清单里缺了国内信息量最大的那一条：这个岗为什么空着。

`07-interview-prep.md` 的反问清单写得很全 —— 岗位、团队、技术、文化、
待遇（薪资结构 / 公积金 / 试用期 / 流程时间线，还有「哪一轮问什么本身是一道
考题」和优先级）。但整份清单里没有一条问**这个位置为什么空着**。

实测 2026-08-23：全仓 `新设` / `替补` / `为什么空缺` / `上一位` / `前任` /
`离职率` **一次都没出现过**。

两种答案要接的下一句完全不同，而这决定了这个岗值不值得继续：

    新增 → 方向可能还没定、预算只批到年底，做半年被并掉
    替补 → 上一位做了多久？只做几个月、或者「换过几个人了」，问题多半不在人身上

## 它和第三步「蓄水池嫌疑」是同一件事的两面

框架第三步看的是**这条职位在被怎样发布**（反复顶上去却一直没招到）；
这一条问的是**这个位置为什么空着**。两边都指向同一个问题时，
那就不是发布方式的事了。

## 顺带修掉一处它自己引发的冲突

`job-interview.md` Step 3.5 的默认档是「初筛问岗位与团队，专业面问技术与成长」——
而这一条归在「关于岗位」，照那句会被排进 **HR 初筛**，恰恰是它最问不出东西的
一轮（HR 通常只知道有这个 headcount，不知道人为什么走）。
那一节本来就有正确的判据在下面（「**这一关答不了的**……都是把问题递错了人」），
只是上面那句默认档会先把它排错。所以给默认档加了一句：分类只是默认档，
真正的判据是这一关的人答不答得了。
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PREP = (ROOT / "workflows" / "reference"
        / "07-interview-prep.md").read_text(encoding="utf-8")
JI = (ROOT / "workflows" / "job-interview.md").read_text(encoding="utf-8")
EVAL = (ROOT / "workflows" / "reference"
        / "04-job-evaluation.md").read_text(encoding="utf-8")


def about_the_job() -> str:
    i = PREP.index("**关于岗位**")
    return PREP[i:PREP.index("**关于团队**", i)]


class TheQuestionExists(unittest.TestCase):
    def test_each_vacancy_type_has_a_distinct_follow_up(self):
        import re
        section = about_the_job()
        questions = {}
        for branch in ("新增", "替补"):
            match = re.search(r"^\s*[-*] .*?" + branch + r".*?[？?]", section, re.M)
            self.assertIsNotNone(match, branch)
            questions[branch] = match[0].strip()
        self.assertNotEqual(questions["新增"], questions["替补"])
        self.assertIn("蓄水池嫌疑", section)
    def test_the_posting_side_signal_really_exists(self):
        """引了框架那一条，它得真的在。"""
        self.assertIn("| **蓄水池嫌疑** |", EVAL)

    def test_job_questions_cover_the_decision(self):
        import re
        section = about_the_job()
        for topic in ("节奏|工时", "目标|标准", "挑战|难点"):
            self.assertRegex(section, rf"(?:{topic}).*?[？?]")


class TheRoundMappingDoesNotMisrouteIt(unittest.TestCase):
    def _s35(self):
        block, = [s for s in re.split(r"(?m)^### ", JI)
                  if "投前必问" in s and "07-interview-prep.md" in s and "初筛" in s]
        return " ".join(block.replace("*", "").split())

    def test_answerability_overrides_default_round(self):
        s = self._s35()
        self.assertRegex(s, r"分类[^。]*默认[^。]*答不答得了")
        self.assertRegex(s, r"新增[^。]*(?:补上来|替补)[^。]*。?[^。]*留到用人部门")
        self.assertRegex(s, r"初筛[^。]*岗位[^。]*团队[^。]*专业面[^。]*技术[^。]*成长")
        self.assertRegex(s, r"HR[^。]*技术栈[^。]*技术面试官[^。]*薪资[^。]*错")
        self.assertLess(s.index("投前必问"), s.index("默认"))


class TheInterviewCommandStillReadsTheReference(unittest.TestCase):
    """这一条加在 `07` 里。`/job-interview` 不读它的话，等于没加。"""

    def test_it_reads_the_reference(self):
        self.assertIn("workflows/reference/07-interview-prep.md", JI)

    def test_the_prep_pack_has_a_reverse_question_section(self):
        self.assertRegex(JI, r"(?ms)^### [^\n]*\n+(?:\*+)?先[^。]*evaluation\.md[^。]*投前必问")

    def test_the_stage_map_still_distinguishes_the_rounds(self):
        """「用人部门那一轮」要是分不出来，这条就落不了地。"""
        for role in ("HR 初面", "专业面 / 业务面"):
            with self.subTest(role=role):
                self.assertIn(role, PREP)


if __name__ == "__main__":
    unittest.main()
