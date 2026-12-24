import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import jd_store as store


class Recovery(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = patch.object(store, "ROOT", Path(tmp.name))
        root.start()
        self.addCleanup(root.stop)
        self.user = "sample"
        self.apps = store.ROOT / "users" / self.user / "documents" / "applications"
        self.job = dict(url="https://example.org/post/1", title="产品经理", company="甲公司")
        self.path = store.store_dir(self.user) / (store.key_for(self.job["url"], self.job["title"]) + ".json")
        self.path.parent.mkdir(parents=True)
        (self.path.parent.parent / "seen_jobs.json").write_text(
            json.dumps({"seen": {"job": self.job}}), encoding="utf-8")
        self.header = "# 产品经理 - 甲公司\n- 原始链接：https://example.org/post/1\n"
        self.body = "岗位职责：\n" + "跟进产品需求与测试。"*6 + "\n任职要求：\n" + "能独立完成调研。"*6

    def post(self, text, folder="one"):
        path = self.apps / folder / "posting.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def test_job_link_label_in_new_snapshots(self):
        self.post(self.header.replace("原始链接", "职位链接") + "## 职位描述（原文）\n" + self.body)
        self.assertEqual(len(store.recover_postings(self.user, False)), 1)

    def test_dry_run_exact_recovery_and_repeat(self):
        self.post(self.header + "## JD 正文（浏览器实抓）\n" + self.body +
                  "\n> 评估备注\n## JD 原文\n本轮没取到 JD 正文。")
        self.assertEqual(len(store.recover_postings(self.user, False)), 1)
        self.assertFalse(self.path.exists())
        self.assertEqual(len(store.recover_postings(self.user, True)), 1)
        self.assertEqual(json.loads(self.path.read_text(encoding="utf-8"))["description"], self.body)
        self.assertEqual(store.recover_postings(self.user, True), [])

    def test_unverified_or_conflicting_sources_are_not_saved(self):
        valid = self.header + "## JD 原文\n" + self.body
        for text in (valid.replace("公司", "企业"), valid.replace("产品经理", "产品经理助理"),
                     valid.replace("/1", "/11"), valid.replace("JD 原文", "摘要"),
                     valid + "登录查看完整内容", valid + "（节选）", valid + "\n> 注释\n还有一段职责",
                     self.header + "## JD 原文\n" + "本轮没取到 JD 正文。"*15):
            with self.subTest(text=text):
                self.post(text)
                self.assertEqual(store.recover_postings(self.user, True), [])
        self.post(valid)
        self.post(valid + "另有要求", "second")
        self.assertEqual(store.recover_postings(self.user, True), [])
        self.assertFalse(self.path.exists())

    def test_never_replaces_an_existing_detail(self):
        self.post(self.header + "## 职位描述（原文）\n" + self.body)
        self.path.write_bytes(b"{}")
        self.assertEqual(store.recover_postings(self.user, True), [])
        self.assertEqual(self.path.read_bytes(), b"{}")
