# -*- coding: utf-8 -*-
"""出材料之前先查一次详情库——不查的代价是把明天的抓取额度花在同一段字上。

详情库这个文件的第一行写着「抓过的 JD 存下来，**不重抓**」，Python 侧也确实
照做（`fetch_details.py` 逐个 `has_body` 跳过已有的）。漏的是**由 AI 执行、
不由工具执行**的那条路：`/job-apply` 第 0 步原来直接就是「调猎聘 CLI」
「用网页抓取能力抓」，手上有正文也照抓一遍。

实测代价（活动用户 2026-08-27）：那一轮 `/job-apply` 批量要跑 144 个岗，
其中 **138 个的正文详情库里已经有了**（猎聘 132、前程无忧 5、BOSS 4、智联 3）。
抓取额度是这里最稀缺的资源——每次请求之间要隔 8/4/3 秒、撞了风控整站冷却 24 小时。

修法只能是**读文件**，不能是敲工具：`/job-apply` 对外承诺不依赖 Python
（README 与 SETUP 都这么写，`test_materials_gap_nudge` 盯着）。好在不需要——
批量本来就在读面板快照（`users/<活动用户>/job_scraper/dashboard/data.json`），
而那里每个岗的 `id` **就是**详情库的
文件名（两边同一个 `stable_id(url, title)`），`cat` 一下就够了。

第一版在这里加了个 `jd_store.py --get`，当场被那条测试拦下。拦对了：
真需要的东西是一行 `cat`，多出来的那个 flag 既破坏承诺又没有别的调用方。
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import jd_store  # noqa: E402

APPLY = (ROOT / "workflows" / "job-apply.md").read_text(encoding="utf-8")


def cache_step(text):
    import re
    before, separator, _ = text.partition("cli.ts detail")
    if not separator:
        raise ValueError("未找到详情调用")
    steps = [s for s in re.split(r"(?m)^#{2,4} ", before)
             if "job_scraper/details/" in s and "grep -l" in s and re.search(r"(?m)^cat ", s)]
    step, = steps
    return step


class TheWorkflowChecksBeforeItFetches(unittest.TestCase):
    def test_lookup_by_id_and_link_precedes_cli_and_stays_python_free(self):
        seg = cache_step(APPLY)
        self.assertRegex(seg, r"cat [^\n]*details/[^\n]*id[^\n]*\.json")
        self.assertRegex(seg, r"grep -l [^\n]*链接[^\n]*details/\*\.json")
        self.assertNotRegex(seg, r"python\s+tools/\S+\s+--get")
        with self.assertRaises(ValueError):
            cache_step("cli.ts detail\n" + APPLY)

    def test_fetch_only_on_missing_body(self):
        seg = cache_step(APPLY)
        self.assertRegex(seg, r"(?:读到|命中|已有正文)[^。]*(?:一条都不跑|不重抓|跳过抓取)")
        self.assertRegex(seg, r"(?:不在|缺失)[^。]*description[^。]*空[^。]*抓")
        from _cli import JD_MIN_BODY
        for body, usable in ((None, False), ("", False), ("  ", False),
                             ("岗" * (JD_MIN_BODY - 1), False), ("岗" * JD_MIN_BODY, True)):
            with self.subTest(body=body):
                self.assertEqual(jd_store.has_body({"description": body}), usable)
        self.assertFalse(jd_store.has_body(None))


class TheConsumerAndTheMergeListAgree(unittest.TestCase):
    """消费者读职位库的哪个键，回填表就得搬哪个键——两处对不上，读到的恒为空。

    这是 `validThrough`/`deadline`、`datePosted`/`date` 之后同一形状的第三处：
    两边都「有」这个字段，中间没人把它接上，于是那条规则从上线起就没生效过。
    区别是这次不是名字不同，是**回填表里压根没有它**。
    """

    def test_only_populated_titles_reach_the_consumer(self):
        import json
        import tempfile
        from unittest.mock import patch
        import _cli
        import fetch_details as fd
        with tempfile.TemporaryDirectory() as tmp, patch.object(jd_store, "ROOT", Path(tmp)), \
                patch.object(fd, "ROOT", Path(tmp)), patch.object(fd.pb, "load", return_value={}):
            seen = {}
            for i, title in enumerate([None, "", "人事经理"]):
                row = dict(url=f"https://example.org/job/{i}", title="研发", portal="BOSS", status="new")
                seen[str(i)] = row
                jd_store.save("demo", dict(row, recruiterTitle=title, description="任职条件" * _cli.JD_MIN_BODY))
            path = Path(tmp) / "users/demo/job_scraper/seen_jobs.json"
            path.write_text(json.dumps({"seen": seen}), encoding="utf-8")
            self.assertEqual(fd.browser_todo("demo"), [])
            summary = jd_store.merge_into_seen("demo", apply=True)
            self.assertEqual(summary["filled"]["recruiterTitle"], 1)
            saved = json.loads(path.read_text(encoding="utf-8"))["seen"]
            self.assertNotIn("recruiterTitle", saved["0"])
            self.assertNotIn("recruiterTitle", saved["1"])
            self.assertEqual(saved["2"]["recruiterTitle"], "人事经理")
            self.assertEqual(_cli.counterpart_of(saved["2"]["recruiterTitle"], False),
                             _cli.counterpart_of("HR", False))
            self.assertEqual(jd_store.merge_into_seen("demo", apply=True)["entries"], 0)


if __name__ == "__main__":
    unittest.main()
