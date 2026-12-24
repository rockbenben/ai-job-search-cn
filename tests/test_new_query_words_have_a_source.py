# -*- coding: utf-8 -*-
"""「改搜索词」是三处引导指向的杠杆，而**新词从哪来**没人说。

面板现在有三处把人送去 `/job-setup --section search`：行业对口那批见底、
英语挡路那一栏、投后四格那句「不是简历写得不好，是投的地方不对」。
重跑那一节的人多半正是因为「投了没回音、多数是行业对不上」才来的。

那一节确实先读实测（`query_yield`）—— 但**那张表只能给现有的词打分**：
哪个词该停、哪个词值得往新平台扩。它给不出一个新词。

而原料一直在：`resume_insight.sweetSpot.industries` —— **他行业经验够得上的
那批岗，实际落在哪些行业**。实测活动用户 2026-08-23，107 个行业对口的岗里：

    互联网 23 · 计算机软件 19 · IT服务 11 · 未标 10 · 电子商务 8 · 人工智能 7

而「行业/领域关键词」那一问取的是**他自己说的**（从 `candidate.md` 读）。
两者不是一回事：他说的是想去的，实测说的是够得着的。

**这条规矩仍然行业无关**：那几个行业名是从他自己的语料里数出来的
（每个岗的 `compIndustry`，只数行业经验 ≥60 的那批），换个人跑出来就是另一组词。
同本节开头「不要举例」那条的理由 —— 写死一份行业清单才是预设。
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SETUP = (ROOT / "workflows" / "job-setup.md").read_text(encoding="utf-8")


class TheRerunKnowsWhereNewWordsComeFrom(unittest.TestCase):
    def test_industry_proposals_use_personal_evidence_and_require_confirmation(self):
        group, = [s for s in re.split(r"(?m)^#### ", SETUP) if "sweetSpot.industries" in s]
        text = re.sub(r"[\s*>]", "", group)
        for rule in (
            r"query_yield\.py", r"(?:现有|已有)[^。]*词[^。]*(?:给不出|不能|无法)[^。]*新词",
            r"(?:停一停|暂停|停用)[^。]*词", r"(?:自己的|个人|本人)[^。]*compIndustry",
            r"(?:问|请)[^。]*(?:值得|要不要|选择|确认)",
            r"(?:别|禁止|不得|不要)[^。]*行业名[^。]*(?:查询词|单搜|单独搜)",
            r"(?:主岗位名|岗位名)[^。]*(?:组合|搭配)[^。]*PRIORITY_2_CATEGORY_NAME",
            r"(?:不足|少于|低于)10份[^。]*(?:跳过|省略)",
            r"(?:不一致|冲突)[^。]*实测[^。]*(?:为准|优先)[^。]*(?:差异|说明)",
            r"想去[^。]*(?:够得着|匹配|能去)", r"(?:不要|不许|不|禁止)举例",
        ):
            with self.subTest(rule=rule):
                self.assertRegex(text, rule)


class TheFieldReallyExists(unittest.TestCase):
    def test_ten_assessments_required_and_domain_cutoff_is_inclusive(self):
        import sys
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        sys.path.insert(0, str(ROOT / "tools"))
        import export_web_data as ex
        with (TemporaryDirectory() as tmp, patch.object(ex, "ROOT", Path(tmp)),
              patch.object(ex, "_read_pair", side_effect=lambda row: row["scores"])):
            self.assertEqual(ex.SWEET_SPOT_DOMAIN, 60)
            for industry in ("医药", "物流"):
                seen = {str(i): dict(url=f"https://example.org/{i}", title="岗位",
                                     scores=(90, 59), compIndustry="其它") for i in range(9)}
                self.assertIsNone(ex.resume_insight("u", seen, Path(tmp)))
                seen["9"] = dict(url="https://example.org/9", title="岗位",
                                 scores=(50, 60), compIndustry=industry)
                result = ex.resume_insight("u", seen, Path(tmp))["sweetSpot"]
                self.assertEqual((result["total"], result["count"]), (10, 1))
                self.assertEqual(result["industries"], [{"name": industry, "n": 1}])

    def test_a_real_snapshot_carries_it(self):
        import json
        p = ROOT / "web" / "public" / "data.json"
        if not p.is_file():
            self.skipTest("还没导出面板数据")
        ss = (json.loads(p.read_text(encoding="utf-8"))
              .get("resumeInsight") or {}).get("sweetSpot")
        if not ss:
            self.skipTest("这份快照里没有市场反馈")
        self.assertTrue(ss.get("industries"), "行业分布是空的")
        self.assertTrue(all({"name", "n"} <= set(x) for x in ss["industries"]))


if __name__ == "__main__":
    unittest.main()
