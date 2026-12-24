# -*- coding: utf-8 -*-
"""`/job-expand` 是唯一从**对内文件**往**对外资料**搬内容的命令，而它不知道保密这回事。

全文搜 `job-expand.md`（实测 2026-08-24）：`保密` 0 命中、`脱敏` 0 命中、
`客户名` 0 命中、`可披露` 0 命中。

而它扫的是 `documents/` —— 他的旧简历、在线简历导出、推荐信。**那些都是对内
写的**：客户名、当事人、内部项目代号、未公开的成果在里面自由出现，因为写它们
的时候没打算给下一家看。这一步把它们挖成「能力信号」写进 `candidate.md`，
而 `candidate.md` 是话术与简历**唯一**的事实来源。**一条挖错的，最后是发出去的。**

## 规则早就有了，只是这一步够不着

`03-writing-style.md` 铁律 6「别人的秘密不是你的证据」写得很全，还配了一张
脱敏对照表；`profile.example/candidate.md` 的「作品与项目的分层」也有
「可披露口径」那一列（三选一：能点名 / 只能脱敏 / 完全不能提）。

**但 `/job-expand` 的落点表里根本没有那张表这一行**，更没提那一列。于是挖进去
的条目一律不带口径，而铁律 6 对没标的只能降级成「起草前问用户一句」——
每条都问等于不问。

## 「这是不是我的能力」和「这条能不能对外说」是两个问题

而且**答案常常相反**：一个人最硬的经历，往往正是最不能点名的那条
（律师的当事人、会计师的委托方、销售的客户名单、设计师未授权的稿）。
Step 4 把两问混在一起，用户点头的是前一个。
"""
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
EXP = (ROOT / "workflows" / "job-expand.md").read_text(encoding="utf-8")
STYLE = (ROOT / "workflows" / "reference"
         / "03-writing-style.md").read_text(encoding="utf-8")
TPL = (ROOT / "profile.example" / "candidate.md").read_text(encoding="utf-8")


def flat(s: str) -> str:
    s = " ".join(re.sub(r"^\s*(?:>|#:?)\s?", "", s, flags=re.M).split())
    return re.sub(r"(?<=[一-鿿，。；：、（）「」])"
                  r" +(?=[一-鿿，。；：、（）「」])", "", s)


def disclosure():
    section, = [s for s in re.split(r"(?m)^#{2,4} ", EXP)
                if "可披露口径" in s and "03-writing-style.md" in s]
    return flat(section).replace("*", "").replace("`", "")


class ProjectDisclosure(unittest.TestCase):
    def test_mapping_matches_actual_writer_and_template(self):
        import sys
        from tempfile import TemporaryDirectory
        from datetime import date
        from unittest.mock import patch
        with patch.object(sys, "path", [str(ROOT / "tools"), *sys.path]):
            import profile_expand as pe

        self.assertIn("| 线 | 起始 | 项目 | 只能主张 | 可披露口径 |", TPL)
        self.assertEqual(pe.DISCLOSURE, ("能点名", "只能脱敏", "完全不能提"))
        for doc in (disclosure(), TPL, STYLE):
            self.assertRegex(doc.replace("*", ""), r"可披露口径[^。]*能点名\s*/\s*只能脱敏\s*/\s*完全不能提")
        block, = [s for s in EXP.split("\n\n") if "| 主力能力" in s and "领域知识" in s]
        with TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp).resolve()
            target = root / "profile/candidate.md"
            target.parent.mkdir()
            target.write_text(TPL, encoding="utf8")
            today = date(2025, 1, 1)
            item = dict(group="项目", confirmed=True, source="推荐信", text="测试项目",
                        claim="参与", track="甲", start="2024")
            for mode in pe.DISCLOSURE:
                change, = pe.prepare(root, [dict(item, disclosure=mode)], today)
                self.assertEqual(change["file"], target.name)
                self.assertEqual(change["section"], "作品与项目的分层")
                self.assertEqual(change["content"].split("|")[-2].strip(), mode)
            for bad in (dict(item, disclosure=""), dict(item, disclosure="随意"),
                        dict(item, confirmed=False, disclosure="能点名")):
                with self.assertRaises(ValueError):
                    pe.prepare(root, [bad], today)
            for group in ("主力能力", "次要能力", "领域知识", "工作方法", "证照类", "项目", "工具"):
                self.assertIn(group, block)
                self.assertIn(pe.GROUPS[group], block)
            self.assertEqual(target.read_text(encoding="utf8"), TPL)

    def test_private_evidence_requires_separate_permission_before_public_use(self):
        seg = disclosure()
        for word in ("客户", "当事人", "患者", "学生", "代号"):
            self.assertIn(word, seg)
        self.assertRegex(seg, r"(?:对内|内部)[^。]*对外|对内.*发出去")
        self.assertRegex(seg, r"定位[^。]*必须[^。]*填")
        self.assertRegex(seg, r"(?:单独|另行)[^。]*问[^。]*能力")
        self.assertRegex(seg, r"点名吗？[^。]*脱敏[^。]*不能提")
        self.assertRegex(seg, r"跳过[^。]*(?:不写|禁止写)[^。]*报告[^。]*(?:等|确认)")
        self.assertRegex(seg, r"执业[^。]*(?:违规|风险)[^。]*保密")
        self.assertRegex(seg, r"脱敏[^。]*03[^。]*(?:表|口径)")

    def test_style_guide_redaction_and_permission_fallback(self):
        style = flat(STYLE).replace("*", "")
        self.assertRegex(style, r"前雇主[^。]*客户[^。]*商业秘密[^。]*保密义务")
        self.assertRegex(style, r"核对授权[^。]*脱敏[^。]*职责[^。]*方法")
        self.assertRegex(style, r"\|\s*不能写\s*\|\s*脱敏后\s*\|")
        self.assertRegex(style, r"资料[^。]*(?:没标|未标)[^。]*起草前[^。]*问用户")


class TheSignalItLeansOnIsReal(unittest.TestCase):
    """现算：这一步真的在读那几个目录，而那些目录真的可能装着这类文件。"""

    def test_expand_really_scans_the_documents_dir(self):
        s = flat(EXP)
        self.assertIn("documents/cv/", s)
        self.assertIn("documents/references/", s)

    def test_expand_really_writes_into_the_profile(self):
        mapping, = [s for s in re.split(r"(?m)^### ", EXP) if "| 主力能力" in s]
        self.assertIn("profile/candidate.md", mapping)

    def test_the_profile_is_the_only_source_for_outbound(self):
        """「一条挖错的最后是发出去的」建立在这句上 —— 它变了就要重看。"""
        apply_md = (ROOT / "workflows" / "job-apply.md").read_text(encoding="utf-8")
        self.assertRegex(
            flat(apply_md) + flat(STYLE),
            r"唯一来源|唯一的事实来源|一切事实主张的唯一来源")

    def test_the_active_user_actually_has_documents(self):
        """他真放了东西进去，这条才不是纸上规则。"""
        p = ROOT / ".active_user"
        if not p.is_file():
            self.skipTest("没有活动用户")
        d = (ROOT / "users" / p.read_text(encoding="utf-8").strip() / "documents")
        if not d.is_dir():
            self.skipTest("这位用户还没有 documents/")
        files = [f for f in d.rglob("*") if f.is_file()
                 and "applications" not in f.parts]
        if not files:
            self.skipTest("documents/ 下还没有他自己放的文件")
        self.assertGreater(len(files), 0)


if __name__ == "__main__":
    unittest.main()
