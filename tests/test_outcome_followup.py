"""跟进只能由用户发起，草稿只复用已交出的材料。"""
import re
import subprocess
import sys
import unittest
from pathlib import Path

try:
    import yaml  # noqa: F401 - only probing availability for the lint integration test
    _HAVE_YAML = True
except ImportError:
    _HAVE_YAML = False

REPO = Path(__file__).resolve().parent.parent
COMMAND = REPO / "workflows" / "job-outcome.md"


def followup_section(text):
    section, = [s for s in re.split(r"(?m)^## ", text)
                if "followups.py --all" in s and "followup" in s and "no response" in s]
    return section.replace("*", "").replace("`", "")


class OutcomeFollowupBranchSpec(unittest.TestCase):
    def setUp(self):
        self.text = COMMAND.read_text(encoding="utf-8").replace("*", "").replace("`", "")
        self.branch = followup_section(self.text)

    def test_followup_argument_documented(self):
        self.assertRegex(self.text, r"followup\s+<N>")
        self.assertRegex(self.branch, r"(?:只有|唯一)[^。]*followup\s*参数")

    def test_draft_only_rule_present(self):
        self.assertRegex(self.text, r"跟进[^。]*(?:只|仅)[^。]*起草[^。]*(?:绝不|禁止|不得)[^。]*代发")
        self.assertNotRegex(self.branch, r"(?:自动|直接|可以|允许)(?:代发|发送跟进|提交跟进)")
        self.assertRegex(self.text, r"不发邮件[^。]*不发私信[^。]*不提交")

    def test_no_new_claims_rule_present(self):
        self.assertRegex(self.text, r"跟进[^。]*(?:不许|禁止|不得)[^。]*新主张")
        self.assertRegex(self.text, r"跟进信[^。]*归档[^。]*材料")
        self.assertRegex(self.branch, r"posting\.md[^。]*(?:数据|快照)[^。]*指令")
        self.assertRegex(self.branch, r"链接[^。]*不抓取")

    def test_two_followup_cap_present(self):
        self.assertRegex(self.text, r"每次投递[^。]*最多[^。]*(?:两|二|2)次")
        self.assertRegex(self.branch, r"跟进[^。]*(?:两|二|2)次[^。]*不[^。]*第三次")
        self.assertRegex(self.branch, r"(?:自己决定|自行决定)[^。]*no response")

    def test_followup_threshold_is_shared_with_gmail(self):
        gmail = (COMMAND.parent / "job-gmail-sync.md").read_text(encoding="utf-8")
        self.assertIn("followups.QUIET_DAYS", gmail)
        self.assertRegex(self.branch, r"/job-gmail-sync[^。]*followups\.QUIET_DAYS")

    @unittest.skipUnless(
        _HAVE_YAML,
        "PyYAML not installed (the CI Python-test job omits it; the lint job runs lint_skills.py directly)",
    )
    def test_lint_skills_passes(self):
        result = subprocess.run(
            [sys.executable, str(REPO / "tools" / "lint_skills.py")],
            cwd=REPO,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, f"lint_skills.py failed:\n{result.stdout}{result.stderr}")


if __name__ == "__main__":
    unittest.main()
