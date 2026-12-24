"""Both ingestion paths must produce the key used by readers."""
from unittest import mock
from tempfile import TemporaryDirectory
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tests"))
import export_web_data as ex  # noqa: E402
import jd_store  # noqa: E402
import fetch_details as fd  # noqa: E402


class TheKeyMatchesWhatReadersLookUp(unittest.TestCase):
    def test_a_renamed_detail_still_lands_under_the_library_title(self):
        """详情页改了名，存下来的那份仍要能按职位库的标题读回来。"""
        url = "https://example.invalid/job/1"
        lib, detail = "AI研发效能岗", "证券公司AI治理岗"
        # 修好之后的行为：键按 lib 算
        self.assertEqual(jd_store.key_for(url, lib),
                         ex.stable_id(url, lib))
        # 而按详情页标题算出来的是另一个键 —— 这就是当初废掉那 6 份的原因
        self.assertNotEqual(jd_store.key_for(url, lib),
                            jd_store.key_for(url, detail),
                            "两个标题算出同一个键？那这条测试就失去意义了")

    def test_both_paths_share_the_library_key_even_after_a_rename(self):
        entry = dict(url="https://example.org/1", title="列表标题", company="示例")
        body = "岗位职责" * 50
        with TemporaryDirectory() as tmp, mock.patch.object(jd_store, "ROOT", pathlib.Path(tmp)):
            for mode in ("fetch", "stdin"):
                with self.subTest(mode=mode):
                    d = pathlib.Path(tmp) / "users" / mode / "job_scraper"
                    d.mkdir(parents=True)
                    (d / "seen_jobs.json").write_text(json.dumps({"k": entry}), encoding="utf8")
                    if mode == "fetch":
                        detail = dict(entry, title="详情标题", description=body)
                        with mock.patch.object(fd, "find_runtime", return_value=[]):
                            result = fd.run(mode, [entry.copy()], True, budget={},
                                            fetch=lambda *args: detail)
                        self.assertEqual(result["ok"], 1)
                    else:
                        jd_store.save_from_text(mode, entry["url"], body, apply=True)
                    stored = jd_store.load(mode, entry["url"], entry["title"])
                    self.assertEqual(stored["title"], entry["title"])
                    self.assertEqual(stored["company"], entry["company"])
                    self.assertEqual(stored["description"], body)
                    if mode == "fetch":
                        self.assertEqual(stored["detail_title"], "详情标题")
                    self.assertIsNone(jd_store.load(mode, entry["url"], "详情标题"))


if __name__ == "__main__":
    unittest.main()
