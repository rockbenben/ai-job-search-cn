import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import score
import scoring


class DeepRepair(unittest.TestCase):
    def test_weighted_table_and_manual_decisions(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(score, "ROOT", Path(tmp)), \
                patch.object(score, "_bounds", return_value=(45, (72, 96))):
            user = Path(tmp) / "users/u"
            store = user / "job_scraper/seen_jobs.json"
            store.parent.mkdir(parents=True)
            jobs = {}
            dims = {"技能与经验": 52, "强度与公司性质": 62, "发展与风险": 58, "薪资与职级": 25}
            for key in ("first", "other", "review", "adjustment", "conflict", "closed"):
                b = dict(dims, 来源="深评")
                if key == "adjustment":
                    b["专业减分"] = -5
                url = f"https://example.com/{key}"
                jobs[key] = dict(url=url, title=key, company=key, salary="15-45k",
                                 status="expired" if key == "closed" else "ranked",
                                 rank_score=scoring.composite(dims), rank_verdict="可以考虑", rank_breakdown=b)
                folder = user / "documents/applications" / key
                folder.mkdir(parents=True)
                (folder / "posting.md").write_text(f"原始链接：{url}", encoding="utf-8")
                text = ("## 评分明细\n\n| 维度 | 权重 | 分 | 依据 |\n|---|---|---|---|\n"
                        "| 技能与经验 | 30% | 52 | 说明 |\n| 薪资与职级 | 25% | 25 | 说明 |\n"
                        "| 强度与公司性质 | 20% | 62 | 说明 |\n| 发展与风险 | 25% | 58 | 说明 |\n"
                        "\n**综合得分：49/100**\n\n### 结论：可以考虑\n")
                if key == "review":
                    text += "> 复核：保留原数字和历史评估依据。\n"
                if key == "conflict":
                    text = text.replace("52", "53")
                (folder / "evaluation.md").write_text(text, encoding="utf-8")
                line = "- 评分：49 分，属于「可以考虑」"
                (folder / "outreach.md").write_text(line + "\n## 记录\n" + line, encoding="utf-8")
            store.write_text(json.dumps({"seen": jobs}), encoding="utf-8")
            changes, _ = score.plan("u", deep=True)
            self.assertEqual([r["key"] for r in changes], ["first", "other"])
            self.assertIn("| 薪资与职级 | 25% | 55 |", changes[0]["text"])
            self.assertIn("上沿 54 万已达到底线", changes[0]["text"])
            self.assertNotIn("16 薪", changes[0]["text"])
            score.main(["--user", "u", "--deep", "--key", "first", "--apply"])
            after = json.loads(store.read_text(encoding="utf-8"))["seen"]
            self.assertEqual(after["first"]["rank_score"], 56)
            out = user / "documents/applications/first/outreach.md"
            self.assertEqual(out.read_text(encoding="utf-8"),
                             line.replace("49", "56") + "\n## 记录\n" + line)
            self.assertEqual(after["other"], jobs["other"])
            self.assertEqual([r["key"] for r in score.plan("u", deep=True)[0]], ["other"])
