"""Render disabled and enabled channels side by side to verify coverage warnings."""
import shutil
import subprocess
import json
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = (ROOT / "web" / "src" / "components"
       / "Portals.tsx").read_text(encoding="utf-8")


class DisabledCoverage(unittest.TestCase):
    def test_coverage_priority_and_display(self):
        # Python-only checkouts still check the selection rule and display inputs.
        self.assertRegex(SRC, r"if\s*\(shownOn\(p\)\s*\|\|\s*!p\.jobs\)\s*return null")
        self.assertRegex(SRC, r"Math\.max\(\s*0,\s*\.\.\.portals\.filter\(\(q\) => shownOn\(q\) && q.jobs\).map\(cov\)")
        self.assertRegex(SRC, r"if\s*\(cov\(p\)\s*<=\s*bestOn\)\s*return null")
        self.assertRegex(SRC, r"Math\.round\(cov\(p\) \* 100\).*Math\.round\(bestOn \* 100\)")
        self.assertRegex(SRC, r'<Tooltip title="[^"]*待评[^"]*(?:打不出分|无法评分|评不了)')
        self.assertRegex(SRC, r"checked=\{shownOn\(p\)\}[^>]*onChange=\{\(\) => void toggle\(p\)\}")
        self.assertIn("is-blocked", SRC)
        self.assertIn("Math.round((p.withJd / p.jobs) * 100)", SRC)
        self.assertRegex(SRC, r"读不到职位详情|无法读取职位详情")

    def test_rendered_warnings_use_coverage_not_volume(self):
        web = ROOT / "web"
        if not shutil.which("bun") or not (web / "node_modules/react").exists():
            self.skipTest("渲染测试需要 Bun 与 web 依赖")
        script = """
            import React from 'react'
            import {renderToStaticMarkup as render} from 'react-dom/server'
            import {Portals} from './src/components/Portals'
            const html = [[3, 2, false], [3, 2, true], [20, 7, false],
                          [200, 50, false], [0, 0, false]].map(([jobs, withJd, enabled]) =>
              render(React.createElement(Portals, {portals: [
                {name: "甲", jobs, withJd, enabled, jd: true},
                {name: "乙", jobs: 100, withJd: 35, enabled: true, jd: true},
                {name: "丙", jobs: 200, withJd: 20, enabled: true, jd: true}
              ]})))
            console.log(JSON.stringify(html))
        """
        result = subprocess.run([shutil.which("bun"), "-"], input=script, cwd=web, capture_output=True,
                                encoding="utf8", timeout=40)
        self.assertEqual(result.returncode, 0, result.stderr)
        first, *rest = json.loads(result.stdout)
        self.assertIn("is-off", first)
        warnings = re.findall(r'class="portal-warn">([^<]+)', first)
        self.assertEqual(len(warnings), 1)
        self.assertRegex(warnings[0], r"67%.*35%")
        self.assertNotRegex(warnings[0], r"[，、]\s+[一-鿿]")
        for page in rest:
            self.assertNotIn('class="portal-warn"', page)


class TheSignalItLeansOnIsReal(unittest.TestCase):
    """有导出时验一次：真的存在「关着的那家覆盖最高」这个局面。"""

    def _portals(self):
        p = ROOT / "web" / "public" / "data.json"
        if not p.is_file():
            self.skipTest("还没导出过")
        ps = json.loads(p.read_text(encoding="utf-8")).get("portals") or []
        if len(ps) < 2:
            self.skipTest("平台太少，比不出来")
        return ps

    @staticmethod
    def _cov(q):
        return (q.get("withJd") or 0) / (q.get("jobs") or 1)

    def test_coverage_really_differs_across_portals(self):
        """四家覆盖都一样的话，这条规则永远不出现，也就白写了。"""
        ps = [q for q in self._portals() if q.get("jobs")]
        covs = {round(self._cov(q), 2) for q in ps}
        self.assertGreater(len(covs), 1,
                           "各家职位描述覆盖没有差别 —— 这条判据失去意义")

    def test_the_note_would_fire_on_this_corpus(self):
        """真出现了就该出现。这条哪天不成立了，说明他把那家打开了 —— 好事，
        但那时这条守卫要改成「不再需要」，别让它悄悄空跑。"""
        ps = self._portals()
        off = [q for q in ps if not q.get("enabled") and q.get("jobs")]
        if not off:
            self.skipTest("四家都开着 —— 没有可比的局面")
        best_on = max([self._cov(q) for q in ps
                       if q.get("enabled") and q.get("jobs")], default=0)
        self.assertTrue(any(self._cov(q) > best_on for q in off),
                        f"关着的那几家覆盖都不比在用的高 —— 这条不会出现，"
                        f"实测记录（关着 66% vs 在用最高 5%）已经过期")


if __name__ == "__main__":
    unittest.main()
