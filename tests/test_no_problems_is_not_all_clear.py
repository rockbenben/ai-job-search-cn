"""Use the evaluated application sample to distinguish resume and targeting issues."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESUME = (ROOT / "workflows" / "job-resume.md").read_text(encoding="utf-8")


class ResumeEvidence(unittest.TestCase):
    def test_audit_branches_on_actual_fit_and_names_missing_evidence(self):
        from tests._rule_sections import raw_section, plain
        block = raw_section(RESUME, "outcomeStats.appliedFit", "resume_insight")
        self.assertRegex(block, r"\| 是 \|[^|\n]*选岗[^|\n]*审核")
        self.assertRegex(block, r"\| 否 \|[^|\n]*证据[^|\n]*改")
        self.assertRegex(plain(block), r"多数|过半")
        self.assertRegex(plain(block), r"(?:读不到|不足).{0,40}(?:别猜|不推断|不猜)")
        self.assertRegex(plain(block), r"必须改.{0,10}(?:无|空).{0,20}不能.{0,24}简历")
        report = raw_section(RESUME, '"必须改"', '"没查的"', "渠道", depth=2)
        self.assertRegex(plain(report), r"必须改.{0,6}空.{0,24}选岗.{0,6}渠道")

    def test_exported_fit_counts_only_scored_applications(self):
        import sys
        sys.path.insert(0, str(ROOT / "tools"))
        import export_web_data as exporter
        jobs, seen = [], {}
        for i in range(11):
            url = f"https://example.org/{i}"
            jobs.append(dict(url=url, title="岗", applied={"status": "applied"} if i < 10 else None))
            seen[url] = dict(title="岗", rank_breakdown={"四维": f"专业能力90×0.6+业务域{30 if i < 6 else 80}×0.4"})
        self.assertIsNone(exporter.outcome_stats(jobs[:9], [], seen)["appliedFit"])
        result = exporter.outcome_stats(jobs, [], seen)["appliedFit"]
        self.assertEqual((result["total"], result["pick"], result["home"]), (10, 6, 4))

    def test_panel_branches_on_fit(self):
        source = (ROOT / "web/src/components/OutcomeStats.tsx").read_text(encoding="utf8")
        self.assertRegex(source, r"\.pick\s*(?:[*/].{0,20})?>.{0,30}\.total|\.pick\s*/.{0,20}\.total")
        self.assertRegex(source, r"选岗|投的地方|投递方向")


if __name__ == "__main__":
    unittest.main()
