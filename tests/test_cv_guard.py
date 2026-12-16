import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from unittest.mock import patch
import verify_pdf as vp


class CVChecks(unittest.TestCase):
    def test_customization(self):
        source = '#section("工作经历")\n#entry(职位: "设计", 时间: "2020")\n- 20%\n- 30%'
        vp.check_sources(source, source.replace("20%\n- 30%", "30%\n- 20%"))
        for bad in (source.replace("20%", "21%"), source.replace("工作经历", "项目"),
                    source.replace("设计", "策划"), source + "[YOUR_PHONE]", source + "\n#entry("):
            with self.subTest(bad=bad), self.assertRaises(vp.VerificationError):
                vp.check_sources(source, bad)

    def test_project_and_title(self):
        for line in ('职位: [示例项目 #text()[甲]]', '头衔: "甲"', '姓名: "甲"'):
            with self.subTest(line=line), self.assertRaises(vp.VerificationError):
                vp.check_sources(line, line.replace("甲", "乙"))

    def test_ceiling_allows_shorter(self):
        with patch.object(vp, "count_pages", return_value=1), patch.object(vp, "run_tool", return_value="中文"):
            vp.verify_pdf(__file__, max_pages=2)
            with self.assertRaises(vp.VerificationError):
                vp.verify_pdf(__file__, max_pages=0)
