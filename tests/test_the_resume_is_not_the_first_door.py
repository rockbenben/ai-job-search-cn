# -*- coding: utf-8 -*-
"""零回音时它让人去审简历，而 93% 的投递里简历还没到对方手上。

`job-apply.md` 那条「简历不是第一道门」写得很清楚：

> **猎聘/BOSS 是先打招呼、对方有兴趣才要简历**

它写在**出材料那一侧**，用来解释「为什么不做定制简历」。而**诊断那一侧**
（自检的「下一步」、面板的同一句）零回音时一律说「回头审一遍简历」——
**同一个仓库，两个相反的模型**。

## 实测（活动用户 2026-08-24）

    已决出结果的投递                76 个
    其中走会话打招呼发出去的        71 个（93%）
    已发出的开场白里踩线的          72/80（90%）
    其中第一行就是铺垫的            68 条

那 68 条第一行长这样：「你好，看到 AI 提效专家这个岗」「您好，我想应聘 AI
高级产品经理」。**在猎聘和 BOSS 的会话列表里，第一行是对方唯一看得见的东西**，
而它的信息量是零。

所以「0 回音」的第一诊断不是简历，是那一行。指向简历不只是次优——它指向的是
**一份对方还没看过的文件**，照它去改是照着错的诊断动刀。

## 什么时候「审简历」仍然是对的

走网申、公共邮箱、校招系统的那批，简历确实一次性提交了。所以这条按**比例**
分流（`CHAT_FIRST_SHARE`），不是无条件把简历那句话删掉——删掉的话，
`test_both_next_steps_agree` 里那条「该指向简历时要指」就成了摆设。
"""
import pathlib
import re
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import build_dashboard as bd  # noqa: E402
import doctor  # noqa: E402

BD = (ROOT / "tools" / "build_dashboard.py").read_text(encoding="utf-8")
DR = (ROOT / "tools" / "doctor.py").read_text(encoding="utf-8")
EX = (ROOT / "tools" / "export_web_data.py").read_text(encoding="utf-8")
APPLY = (ROOT / "workflows" / "job-apply.md").read_text(encoding="utf-8")


def flat(s: str) -> str:
    s = " ".join(re.sub(r"^\s*(?:>|#:?)\s?", "", s, flags=re.M).split())
    return re.sub(r"(?<=[一-鿿，。；：、（）「」])"
                  r" +(?=[一-鿿，。；：、（）「」])", "", s)


BASE = {"applied": 85, "ready": 62, "ready_strong": 4, "interviewing": 0,
        "ranked": 300, "replied": 0, "decided": 76, "applied_months": [],
        "direct_decided": 33, "direct_replied": 0}


def panel(**over):
    c = dict(BASE); c.update(over)
    return bd.next_step(c, True, top_ranked_url="u", n_sellable=9)[0]


def selfcheck(**over):
    st = {"in_repo": True, "user": "u", "gaps": {}, "scraped": 500,
          "ranked": 300, "materials": 60, "offers": 0, **BASE}
    st.update(over)
    return "\n".join(doctor.next_step({"node": True, "web_build": True}, st))


class TheRuleAlreadyExistsUpstream(unittest.TestCase):
    def test_chat_precedes_the_main_resume(self):
        chat, = [p for p in APPLY.split("\n\n")
                 if "猎聘" in p and "BOSS" in p and "resume/main.pdf" in p]
        self.assertRegex(flat(chat), r"(?:打招呼|开场白|先联系)[^。]*(?:兴趣|回复|回应)[^。]*简历")
        self.assertIn("/job-cv", chat)


class TheFieldReachesBothConsumers(unittest.TestCase):
    def test_only_decided_chats_count(self):
        from export_web_data import outcome_stats
        cases = [("interview", "你好", 1), ("rejected", "你好", 1), ("withdrawn", "你好", 0),
                 ("applied", "你好", 0), ("rejected", " ", 0), ("rejected", None, 0)]
        for status, greeting, expected in cases:
            with self.subTest(status=status, greeting=greeting):
                job = dict(applied={"status": status}, materials={"greeting": greeting})
                self.assertEqual(outcome_stats([job], [])["chatDecided"], expected)

    def test_doctor_counts_only_attributable_chats_and_separates_stale_warning(self):
        import contextlib
        import io
        import json
        import tempfile
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp, patch.object(doctor, "ROOT", pathlib.Path(tmp)):
            root = pathlib.Path(tmp)
            (root / "AGENTS.md").touch()
            (root / "workflows").mkdir()
            user = root / "users/demo"
            (user / "profile").mkdir(parents=True)
            (user / "profile/candidate.md").write_text("demo", encoding="utf-8")
            (user / "job_scraper").mkdir()
            (user / "job_scraper/seen_jobs.json").write_text(json.dumps({"seen": {
                "a": {"first_seen": "2000-01-01", "status": "new", "url": "https://example.org/a"}}}))
            (user / "job_search_tracker.csv").write_text(
                "status,source\nrejected,https://example.org/a\nrejected,https://example.org/b\n"
                "applied,https://example.org/c\n", encoding="utf-8")
            for key in "abc":
                folder = user / "documents/applications" / key
                folder.mkdir(parents=True)
                prefix = "- 职位链接：" if key != "b" else ""
                (folder / "outreach.md").write_text(prefix + "https://example.org/" + key, encoding="utf-8")
            stdout = io.StringIO()
            with contextlib.redirect_stdout(stdout):
                state = doctor.check_repo("demo")
            self.assertEqual(state["chat_decided"], 1)
            self.assertTrue(state["waiting_stale"])
            warning, = [s for s in stdout.getvalue().splitlines() if state["waiting_note"] in s]
            self.assertNotIn("/job-rank", warning)


class TheSignalItLeansOnIsReal(unittest.TestCase):
    """现算一遍：这批投递真的大多走的是聊天框。"""

    def _live(self):
        p = ROOT / "web" / "public" / "data.json"
        if not p.is_file():
            self.skipTest("还没导出过面板数据")
        import json
        d = json.loads(p.read_text(encoding="utf-8"))
        o = d.get("outcomeStats") or {}
        if not o.get("buckets"):
            self.skipTest("还没有投递记录")
        return d, o

    def test_most_applications_went_through_a_chat_box(self):
        d, o = self._live()
        bk = {b["k"]: b["n"] for b in o["buckets"]}
        decided = bk.get("约面或更远", 0) + bk.get("被拒", 0) + bk.get("大概率没戏", 0)
        if decided < 10:
            self.skipTest("投递太少，比不出来")
        chat = o.get("chatDecided")
        self.assertIsNotNone(chat, "导出里没有这个字段——链子断在导出这一层")
        self.assertGreater(
            chat, decided * bd.CHAT_FIRST_SHARE,
            f"{chat}/{decided} 走聊天框 —— 这一节的前提不成立了，"
            f"该回头看「审简历」是不是又变成对的建议")

    def test_the_panel_actually_says_it(self):
        """**这一条守的是「别先劝人审简历」，不是「必须出现那句解释」。**

        2026-08-25 这里一度为「先扫收件箱」那一支让过路（那一支后来撤了：
        国内回音不走邮箱）。让路的写法留着没用 —— 零回音只剩一支，
        那句解释就该无条件出现。
        """
        d, _ = self._live()
        txt = ((d.get("nextStep") or {}).get("text") or "")
        cmd = ((d.get("nextStep") or {}).get("command") or "")
        if "一个回音都没有" not in txt:
            self.skipTest("现在不在零回音那一支")
        self.assertNotIn("审一遍简历", txt)
        self.assertNotEqual(cmd, "/job-resume")
        self.assertIn("开场白第一行", txt)


if __name__ == "__main__":
    unittest.main()
