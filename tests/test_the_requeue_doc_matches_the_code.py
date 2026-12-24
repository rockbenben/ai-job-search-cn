# -*- coding: utf-8 -*-
"""验证退回待评时的筛选条件、字段清理、旧结论留存和备份。"""
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tests"))
import _cli  # noqa: E402
import audit_pipeline as AP  # noqa: E402

RANK = (ROOT / "workflows" / "job-rank.md").read_text(encoding="utf-8")


def _doc(text=RANK):
    section, = [s for s in re.split(r"(?m)^#{1,3}\s+", text)
                if re.search(r"tools/audit_pipeline\.py\s+--requeue-unfounded\s+--apply", s)]
    return section.split("--requeue-unfounded --apply", 1)[1].replace("*", "")


def _popped_fields() -> list:
    """**真跑一遍**，读回哪些字段真的被抹掉了。

    原来这里正则 `audit_pipeline.py` 里**字面**写着的那个元组 —— 于是判据钉住的是
    「那一行长什么样」，不是「抹掉了什么」。2026-10-14 把那个字面量提成
    `_cli.RANK_FIELDS`（`audit_pipeline` 两处 + `serve.py` 一处共用）之后，正则当场
    失效、三条用例一起红，红的方式是 `assert None`：**看着像环境坏了，其实是锚没了**。

    改法照的是本文件下面 `test_the_code_really_requeues_the_third_class` 用的那条路
    —— 喂一份临时语料进真代码，读回结果。**带一个控制字段**：它要是也一起没了，
    说明这一支变成了「全抹」，那读出来的名单就只是「跑过」的同义词。

    语料里的 rank 字段是**从 `_cli.RANK_FIELDS` 播种的**，不是抄四个名字：
    抄一份的话，将来往那个元组里加第 5 个字段，语料里压根没有它，抹没抹都看不见，
    判据会对着一个已经不准的数字继续绿（变异实测：加一个字段，全绿）。
    """
    entry = {f: "x" for f in _cli.RANK_FIELDS}
    entry.update({
        "url": "https://x/1", "title": "医药数据产品经理",
        "company": "示例科技", "status": "ranked", "workYears": "5年以上",
        "rank_verdict": "硬门 FAIL (候选人明确排除（航空航天））",
        "rank_score": 40, "rank_date": "2026-10-14",
        "rank_breakdown": {"依据": "x"},
        "note_kept": "控制字段",
    })
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        p = _store(root, {"a": entry}, excludes="生物医药")
        _requeue(root)
        after = json.loads(p.read_text(encoding="utf-8"))["seen"]["a"]
    assert after.get("note_kept") == "控制字段", (
        "连控制字段都被抹了 —— 这一支成了「全抹」，读出来的名单说明不了任何事")
    return sorted(set(entry) - set(after))


def _store(root: Path, entries: dict, excludes="生物医药"):
    d = root / "users" / "u" / "job_scraper"
    d.mkdir(parents=True)
    (d / "details").mkdir()
    (root / "users" / "u" / "profile").mkdir(parents=True)
    (root / "users" / "u" / "profile" / "candidate.md").write_text(
        "\n".join(["# 候选人", "", "## 工作年限", "",
                   "产品方向 3 年，总年限 8 年。", "",
                   "## 明确排除", "", f"- 不做 {excludes}", ""]),
        encoding="utf-8")
    (d / "seen_jobs.json").write_text(
        json.dumps({"seen": entries}, ensure_ascii=False), encoding="utf-8")
    return d / "seen_jobs.json"


def _requeue(root: Path, apply=True):
    old = AP.ROOT
    try:
        AP.ROOT = root
        return AP.requeue_unfounded_gate_fails("u", apply=apply)
    finally:
        AP.ROOT = old


class TheFieldListMatches(unittest.TestCase):
    def test_the_doc_names_every_field_the_code_pops(self):
        seg = _doc()
        for f in _popped_fields():
            with self.subTest(field=f):
                self.assertIn(f"`{f}`", seg, f"代码抹了 {f}，文档没写")

    def test_the_doc_says_the_right_count(self):
        seg = _doc()
        fields = _popped_fields()
        line, = [p for p in seg.split("\n\n") if "rank_breakdown" in p]
        self.assertCountEqual(re.findall(r"`(rank_\w+)`", line), fields)
        self.assertRegex(line, r"抹掉|移除|清除|清空|删除")
        for n in re.findall(r"([零一二三四五六七八九\d]+)\s*个\s*rank", line):
            self.assertEqual(int(n) if n.isdigit() else "零一二三四五六七八九".index(n), len(fields))

    def test_the_breakdown_field_is_actually_popped(self):
        """这一条是文档漏掉的那个 —— 少抹它，导出侧照着四维拆解把判词重建出来。"""
        self.assertIn("rank_breakdown", _popped_fields())


class TheThreeClassesAreAllDescribed(unittest.TestCase):
    #: 每一类 → 它的判据出自哪个检查（文档要指得出来）。
    CLASSES = {
        "年限": "check_years_gate_vs_platform_field",
        "无依据": "check_gate_fail_without_evidence",
        "排除无出处": "check_exclusions_trace_to_the_profile",
    }

    def test_the_doc_no_longer_says_two(self):
        seg = _doc()
        for n in re.findall(r"([两一二三四五六七八九\d]+)\s*类", seg):
            self.assertIn(n, ("三", str(len(self.CLASSES))))
        self.assertEqual(len(re.findall(r"(?m)^\d+[.、] ", seg)), len(self.CLASSES))

    def test_every_class_is_described(self):
        entries = re.split(r"(?m)^\d+[.、] ", _doc())[1:]
        rules = [("经验不限", r"1\s*年", "容差|容忍"),
                 (r"JD.*(?:没|无|缺|未)", r"(?:卡片|字段).*(?:空|缺|无)"),
                 ("candidate.md", "明确排除", "能力边界", "没有|未|不存在|查无|缺失")]
        for terms in rules:
            matches = [i for i, row in enumerate(entries)
                       if all(re.search(t, row.split("\n\n")[0]) for t in terms)]
            self.assertEqual(len(matches), 1, terms)

    def test_the_missing_class_points_at_its_judge(self):
        """新补的那一类要说清判据在哪，否则读的人没法核。"""
        self.assertIn("check_exclusions_trace_to_the_profile", _doc())

    def test_all_three_judges_exist(self):
        for name in self.CLASSES.values():
            with self.subTest(check=name):
                self.assertTrue(hasattr(AP, name), f"{name} 不在了")

    def test_the_code_really_requeues_the_third_class(self):
        """**行为断言。** 只查源码里有没有 `_orphan_exclusions(` 的话，
        把 `anchors` 置空让那一支永不触发，照样绿（变异实测）。"""
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            p = _store(root, {
                "a": {"url": "https://x/1", "title": "医药数据产品经理",
                      "company": "示例科技", "status": "ranked",
                      "workYears": "5年以上",
                      "rank_verdict": "硬门 FAIL (候选人明确排除（航空航天）)",
                      "rank_score": 40},
            }, excludes="生物医药")
            got = _requeue(root)
            after = json.loads(p.read_text(encoding="utf-8"))["seen"]["a"]
        self.assertEqual(got, ["a"],
                         "「航空航天」在他资料里查无此条，却没被退回")
        self.assertEqual(after["status"], "new")

    def test_an_exclusion_that_does_trace_is_left_alone(self):
        """写得出出处的排除是**有效判决**，不许一起退回。"""
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            p = _store(root, {
                "a": {"url": "https://x/1", "title": "医药数据产品经理",
                      "company": "示例科技", "status": "ranked",
                      "workYears": "5年以上",
                      "rank_verdict": "硬门 FAIL (候选人明确排除（生物医药）)",
                      "rank_score": 40},
            }, excludes="生物医药")
            self.assertEqual(_requeue(root), [])
            self.assertEqual(
                json.loads(p.read_text(encoding="utf-8"))["seen"]["a"]["status"],
                "ranked")

    def test_the_other_two_selectors_are_still_wired(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            entry = dict(rank_verdict="硬门 FAIL (工作年限)", title="产品", status="ranked")
            path = _store(root, {k: dict(entry, url="https://x/" + k, workYears=years)
                                 for k, years in (("open", "经验不限"), ("unknown", ""), ("valid", "10年以上"))})
            before = path.read_bytes()
            self.assertCountEqual(_requeue(root, False), ["open", "unknown"])
            self.assertEqual(path.read_bytes(), before)
            self.assertCountEqual(_requeue(root), ["open", "unknown"])
            self.assertEqual(path.with_name("seen_jobs.json.bak-before-requeue").read_bytes(), before)


class TheReceiptIsDocumented(unittest.TestCase):
    def test_the_doc_mentions_it(self):
        """不写下来，读的人以为跑一次就把上一轮的判断丢了，于是不敢跑。"""
        seg = _doc()
        self.assertIn("prev_verdict", seg, "留痕这件事文档一个字没说")
        self.assertRegex(seg, r"(?:先|之前|保留|保存|留存)[^。]*prev_verdict")

    def test_it_separates_the_two_ideas(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            row = dict(rank_verdict="硬门 FAIL (工作年限)", workYears="经验不限",
                       rank_score=30, rank_breakdown={"依据": "经验"}, status="ranked",
                       title="产品", url="https://x/1")
            path = _store(root, {"job": row})
            self.assertEqual(_requeue(root), ["job"])
            job = json.loads(path.read_text(encoding="utf-8"))["seen"]["job"]
            self.assertTrue(set(_cli.RANK_FIELDS).isdisjoint(job))
            receipt = job["prev_verdict"]
            self.assertEqual(receipt["判词"], row["rank_verdict"])
            self.assertEqual(receipt["分"], row["rank_score"])
            self.assertEqual(receipt["依据"], "经验")
            self.assertRegex(receipt["退回于"], r"^\d{4}-\d{2}-\d{2}$")

    def test_the_date_key_matches_what_the_doc_says(self):
        self.assertIn("退回于", _doc(), "日期键的名字文档写的和代码不一样")


class TheUntouchedRulesStaySaid(unittest.TestCase):
    def test_the_doc_says_deep_evaluations_are_skipped(self):
        """代码明确跳过 `evaluated` 的，而文档原来一个字没提 ——
        不写的话，用户不知道深评结论是安全的。"""
        seg = _doc()
        self.assertIn("evaluated", seg)
        self.assertRegex(seg, r"evaluated[^。]*(?:不动|跳过|不改|保留|不退回)")

    def test_the_code_really_skips_them(self):
        """**行为断言。** `e.get("evaluated")` 在函数里出现两次，
        把年限那一支的判断换成 `if False:` 另一处照样在，源码检查绿
        （变异实测）。"""
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            p = _store(root, {
                "a": {"url": "https://x/1", "title": "岗", "company": "示例科技",
                      "status": "ranked", "workYears": "经验不限",
                      "evaluated": True,
                      "rank_verdict": "硬门 FAIL (工作年限)", "rank_score": 40},
            })
            self.assertEqual(_requeue(root), [], "深评过的被退回了")
            after = json.loads(p.read_text(encoding="utf-8"))["seen"]["a"]
        self.assertEqual(after["status"], "ranked")
        self.assertEqual(after["rank_verdict"], "硬门 FAIL (工作年限)")

    def test_the_same_job_without_the_flag_is_requeued(self):
        """对照组：只差 `evaluated` 一个字段 —— 否则上一条可能是别的原因不动。"""
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            _store(root, {
                "a": {"url": "https://x/1", "title": "岗", "company": "示例科技",
                      "status": "ranked", "workYears": "经验不限",
                      "rank_verdict": "硬门 FAIL (工作年限)", "rank_score": 40},
            })
            self.assertEqual(_requeue(root), ["a"])

    def test_no_new_verdict_is_still_promised(self):
        self.assertRegex(_doc(), r"(?:不写|禁止写|不得写|不生成)[^。]*新(?:判词|结论)")

    def test_the_backup_is_still_promised(self):
        seg = _doc()
        self.assertIn("seen_jobs.json.bak-before-requeue", seg)


if __name__ == "__main__":
    unittest.main()
