# -*- coding: utf-8 -*-
"""评分回传字段要有明确去向。临时字段、写盘字段和截止日消费者分别校验。"""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RANK = (ROOT / "workflows" / "job-rank.md").read_text(encoding="utf-8")


def _return_schema():
    from tests._batch_rules import rank_payload
    return rank_payload(RANK)


def _mapping_rows(text=RANK):
    tables = re.findall(r"(?m)(?:^\|.*\|[ \t]*\n?)+", text)
    table, = [t for t in tables if "gate_fail_reason" in t and "scores" in t]
    targets = {}
    for line in table.splitlines()[2:]:
        source, dest = line.strip("|").split("|", 1)
        keys = re.findall(r"`([a-z_]+)`", source)
        if not keys or not dest.strip():
            raise ValueError(f"missing source or destination: {line}")
        for key in keys:
            if key in targets:
                raise ValueError(f"duplicate source: {key}")
            targets[key] = dest.strip()
    return targets


def _returned_fields() -> list:
    """回传 schema 的**顶层**字段。子对象里的门名/维度名不算 —— 它们
    整块落进 `硬性条件` / 四个同名键，表里各有一行说明。"""
    block = _return_schema()
    out, depth = [], 0
    for line in block.splitlines():
        stripped = line.strip()
        m = re.match(r'"([^"]+)"\s*:', stripped)
        if m and depth == 1:
            out.append(m.group(1))
        depth += line.count("{") - line.count("}")
    return out


class TheRulerLightsUp(unittest.TestCase):
    def test_it_finds_the_return_schema(self):
        self.assertIn('"deadline"', _return_schema())
        self.assertGreater(len(_returned_fields()), 8,
                           f"只解析出 {_returned_fields()} —— 顶层字段没取全")

    def test_it_finds_the_mapping_table(self):
        self.assertGreater(len(_mapping_rows()), 8)
        table = "| 字段 | 去向 |\n|---|---|\n| `scores` | rank_breakdown |\n| `gate_fail_reason` | "
        for bad in (table + " |", table + "rank_verdict |\n| `scores` | other |"):
            with self.assertRaises(ValueError):
                _mapping_rows(bad)


class EveryReturnedFieldHasARow(unittest.TestCase):
    def test_nothing_returned_is_missing_from_the_table(self):
        targets = _mapping_rows()
        fields = _returned_fields()
        self.assertEqual(len(fields), len(set(fields)))
        self.assertFalse(set(fields) - targets.keys())
        for field, dest in {
            "status": "status", "deadline": "deadline", "gate_fail_reason": "rank_verdict",
            "work_years_flag": "rank_breakdown.依据", "strengths": "rank_breakdown.依据",
            "gaps": "rank_breakdown.依据", "scores": "rank_breakdown",
            "hard_gates": "rank_breakdown.硬性条件",
        }.items():
            self.assertIn(f"`{dest}`", targets[field])
            self.assertNotRegex(targets[field], "不落盘|不保存|不写入")
        self.assertIn("rank_score", targets["gate_fail_reason"])
        self.assertIn("null", targets["gate_fail_reason"])

    def test_not_stored_is_spelled_out(self):
        targets = _mapping_rows()
        for field in ("key", "location", "language"):
            self.assertRegex(targets[field], r"(?:不|无需|禁止)(?:落盘|保存|写入|存储)")


class TheDeadlineNowHasASlot(unittest.TestCase):
    def test_deadline_is_optional_on_the_write_path(self):
        from tests._batch_rules import writeback
        rule = writeback(RANK)
        self.assertRegex(rule, r'截止日期[^。]*"deadline"\s*:\s*"YYYY-MM-DD"')
        self.assertRegex(rule, r'deadline[^。]*(?:别|勿|不|禁止)[^。]*null')

    def test_the_three_consumers_are_still_there(self):
        from datetime import date, timedelta
        sys.path.insert(0, str(ROOT / "tools"))
        from validate_evaluations import rank_summary
        today = date(2030, 2, 1)
        entries = {str(days): dict(rank_score=80, rank_verdict="值得投",
                                   rank_breakdown={"技能与经验": 85 if days == 8 else 80},
                                   deadline=(today + timedelta(days=days)).isoformat())
                   for days in (7, -1, 8, 0)}
        report = rank_summary(entries, today)
        self.assertEqual([(r["id"], r["urgent"]) for r in report["scored"]],
                         [("8", False), ("0", True), ("7", True)])
        self.assertEqual([(r["id"], r["expired"]) for r in report["excluded"]], [("-1", True)])
        self.assertRegex(RANK, r"7\s*天[^。]*截止[^。]*🔥")
        self.assertRegex(RANK, r"过期[^。]*expired")
        self.assertRegex(RANK, r"技能[^。]*(?:相同|相等|同分)[^。]*截止")

    def test_returned_deadline_is_saved_only_when_present(self):
        import sys
        sys.path.insert(0, str(ROOT / "tools"))
        from validate_evaluations import prepare_rank
        job = dict(status="new", url="example", title="开发")
        record = dict(job, status="ranked", rank_score=None, rank_verdict="粗筛：跳过",
                      rank_date="2026-02-01", rank_breakdown={})
        self.assertNotIn("deadline", prepare_rank(job, record, None, None))
        record["deadline"] = "2026-02-28"
        self.assertEqual(prepare_rank(job, record, None, None)["deadline"], "2026-02-28")
        record["deadline"] = "2026-02-29"
        with self.assertRaises(ValueError):
            prepare_rank(job, record, None, None)


if __name__ == "__main__":
    unittest.main()
