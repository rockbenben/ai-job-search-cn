"""只使用临时用户、示例模板和离线平台适配器。"""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import portal_skill as portal
import resume_audit as audit
from resume_audit import page_count as real_count


class TempRoot(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()


class ResumeAudit(TempRoot):
    def setUp(self):
        super().setUp()
        self.base = self.root / "users/demo"
        self.cv = self.base / "resume/main.typ"
        self.profile = self.base / "profile/candidate.md"
        self.cv.parent.mkdir(parents=True)
        self.profile.parent.mkdir()
        self.cv.write_text('#show regex("80%"): set text(size: 12pt)\n#show: resume.with(\n)\n成果 50%', encoding="utf8")
        self.profile.write_text("资料", encoding="utf8")
        for mock in (patch.object(audit.doctor, "profile_gaps", return_value={"block": []}),
                     patch.object(audit, "page_count", return_value=(2, None))):
            mock.start()
            self.addCleanup(mock.stop)

    def test_unavailable_typst_is_reported_without_reading_an_old_pdf(self):
        with patch.object(audit.subprocess, "run", side_effect=FileNotFoundError):
            self.assertEqual(real_count(self.cv), (None, "没有安装 Typst"))

    def test_only_body_and_not_layout_numbers(self):
        info = audit.inspect(self.base)
        self.assertEqual(info["first_line"], 2)
        self.assertIn("50%", info["body"])
        self.assertNotIn("80%", info["body"])
        self.assertFalse((self.base / "reports").exists())
        for wrong in ("无正文", "#show: resume.with(\n#show: resume.with("):
            self.cv.write_text(wrong, encoding="utf8")
            with self.assertRaises(ValueError):
                audit.inspect(self.base)

    def test_guard_and_applied_mode(self):
        audit.doctor.profile_gaps.return_value = {"block": ["职业目标"]}
        with self.assertRaisesRegex(ValueError, "职业目标"):
            audit.inspect(self.base)
        folder = self.base / "documents/applications/one"
        folder.mkdir(parents=True)
        (folder / "posting.md").write_text("原始链接：https://example.org/a\n岗位要求", encoding="utf8")
        (self.base / "job_search_tracker.csv").write_text(
            "company,role,status,source\n示例,设计,applied,https://example.org/a\n", encoding="utf8")
        info = audit.inspect(self.base, True)
        audit.page_count.assert_not_called()
        payload = {"token": info["token"]}
        with self.assertRaises(ValueError):
            audit.save(self.base, True, payload)
        path = audit.save(self.base, True, dict(payload, 投递覆盖=["full"]))
        self.assertTrue(path.startswith("reports/resume-applied-"))
        self.profile.unlink()
        with self.assertRaises(ValueError):
            audit.inspect(self.base, True)

    def test_duplicate_submissions_share_a_job_but_titles_do_not(self):
        row = dict(url="https://example.org/a", title="设计", posting=None, detail="a.json", partial=True)
        sources = [row, dict(row, posting="posting.md"), dict(row, title="开发"), dict(row, detail=None)]
        result = audit.coverage(sources, ["partial", "full", "partial", "missing"])
        for expected in ("4 条投递", "2 个不同岗位", "1 个仅有节选", "记录有 1 条"):
            self.assertIn(expected, result)
        for invalid in (["full"], ["missing"], ["other"], []):
            with self.assertRaises(ValueError):
                audit.coverage([row], invalid)

    def test_stale_review_and_invalid_input_cannot_write(self):
        token = audit.inspect(self.base)["token"]
        for invalid in ({"建议改": "意见"}, {"其他": []}):
            with self.assertRaises(ValueError):
                audit.save(self.base, False, dict(invalid, token=token))
        self.profile.write_text("改动", encoding="utf8")
        with self.assertRaises(ValueError):
            audit.save(self.base, False, dict(token=token))
        self.assertFalse((self.base / "reports").exists())

    def test_reports_never_overwrite_or_duplicate_resume(self):
        self.cv.with_name("详版.typ").write_bytes(b"\xff")
        before = self.cv.read_bytes()
        info = audit.inspect(self.base)
        payload = dict(token=info["token"], 建议改=["写清职责"])
        first = self.base / audit.save(self.base, False, payload)
        audit.page_count.return_value = (None, "缺少工具")
        second = self.base / audit.save(self.base, False, payload)
        self.assertNotEqual(first, second)
        self.assertTrue(second.stem.endswith("-2"))
        report = first.read_text(encoding="utf8")
        for field in ("页数 2", info["framework"], info["modified"], "详版.typ", "写清职责"):
            self.assertIn(field, report)
        self.assertIn("无法判断投递后没有回复的原因", report)
        self.assertIn("选岗和渠道", report)
        self.assertNotIn("（无）", report)
        self.assertNotIn("## 必须改", report)
        self.assertNotIn("成果 50%", report)
        self.assertIn("缺少工具", second.read_text(encoding="utf8"))
        self.assertEqual(self.cv.read_bytes(), before)


class Portal(TempRoot):
    def setUp(self):
        super().setUp()
        self.skills = self.root / ".agents/skills"
        sample = Path(".agents/skills/liepin-search/cli")
        for file in ("package.json", "tsconfig.json", "tests/helpers.ts"):
            target = self.root / sample / file
            target.parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(ROOT / sample / file, target)
        self.name = "example-search"
        self.cli = self.skills / self.name / "cli"

    def generate(self, name=None):
        portal.scaffold(self.root, name or self.name, "https://www.example.org/?secret=1", "示例 北京", "开发")

    def test_safe_names_and_inventory(self):
        for bad in ("../escape-search", "job-add-portal", "X-search", " x-search"):
            with self.assertRaises(ValueError):
                self.generate(bad)
        self.generate()
        with self.assertRaises(ValueError):
            self.generate()
        skill = (self.cli.parent / "SKILL.md").read_text(encoding="utf8")
        self.assertIn("enabled: false", skill)
        for runtime in ("node", "bun run"):
            self.assertIn(f"Bash({runtime} .agents/skills/{self.name}/cli/src/cli.ts:*)", skill)
        self.assertNotIn("secret", (self.cli.parent / "url-reference.md").read_text(encoding="utf8"))
        self.assertEqual(json.loads((self.cli / "package.json").read_text(encoding="utf8"))["dependencies"], {})
        (self.skills / "shell").mkdir()
        (self.skills / "shell/SKILL.md").touch()
        row, = portal.inventory(self.root)
        self.assertEqual(row["name"], self.name)
        self.assertEqual(row["origins"], ["https://www.example.org"])

    def test_browser_registration_checks_all_sources(self):
        ref = self.root / "workflows/reference"
        ref.mkdir(parents=True)
        (ref / "cdp-portals.md").write_text("https://www.zhipin.com/jobs", encoding="utf8")
        fallback = ref / "search-queries.md"
        fallback.write_text("site:zhipin.com.evil", encoding="utf8")
        url = "https://www.zhipin.com"
        self.assertEqual(portal.browser_gaps(self.root, "BOSS", url), ["search-queries.md"])
        fallback.write_text("site:zhipin.com", encoding="utf8")
        self.assertEqual(portal.browser_gaps(self.root, "BOSS", url), [])
        missing = portal.browser_gaps(self.root, "未登记", url)
        for key in ("PORTAL_DISPLAY", "PORTAL_HOSTS", "PORTAL_FACTS", "PORTALS"):
            self.assertIn(key, missing)
        with patch.object(portal._cli, "PORTAL_DISPLAY", {}):
            self.assertIn("PORTAL_DISPLAY", portal.browser_gaps(self.root, "BOSS", url))

    def fixture(self):
        self.generate()
        commands = self.cli / "src/commands"
        (commands / "search.ts").write_text(
            'export async function search(opts: unknown) { return [1,2].map(id => ({id, '
            'title:"岗位", company:"示例", url:"https://example.org/job"})) }', encoding="utf8")
        (commands / "detail.ts").write_text(
            'export async function detail(id: string) {return {description: "详情"}}', encoding="utf8")

    @unittest.skipUnless(shutil.which("node"), "缺少 Node")
    def test_node_contract(self):
        version = subprocess.check_output(["node", "--version"], text=True).strip()
        if tuple(map(int, version[1:].split(".")[:2])) < (22, 18):
            self.skipTest("需要支持 TypeScript 的 Node")
        self.fixture()

        def run(*args):
            return subprocess.run(["node", "src/cli.ts", *args], cwd=self.cli, capture_output=True,
                                  encoding="utf8", timeout=15)

        for args in (["search"], ["search", "-q", "测试", "--page", "0"], ["detail"]):
            result = run(*args)
            self.assertEqual((result.returncode, result.stdout), (1, ""))
            self.assertTrue(json.loads(result.stderr)["error"])
        result = run("search", "-q", "岗位", "--limit", "1", "--page", "2")
        self.assertEqual(result.returncode, 0, result.stderr)
        output = json.loads(result.stdout)
        self.assertEqual(output["meta"], {"count": 1, "page": 2})
        self.assertIsNone(output["results"][0]["location"])
        self.assertEqual(run("detail", "1", "--format", "plain").stdout.strip(), "详情")

    @unittest.skipUnless(shutil.which("bun"), "缺少 Bun")
    def test_offline_http_policy(self):
        self.generate()
        check = """
            import { fetchText } from './src/helpers.ts'
            const url = new URL('https://example.org')
            globalThis.setTimeout = cb => cb()
            let statuses = [429, 500, 200, 404]
            globalThis.fetch = async () => new Response(null, {status:statuses.shift()})
            if (await fetchText(url) !== '' || await fetchText(url) !== null) throw Error('retry')
            for (const [status, count] of [[403, 1], [503, 7]]) {
              let calls = 0
              globalThis.fetch = async () => { calls++; return new Response(null, {status}) }
              await fetchText(url).then(() => { throw Error('must fail') }, () => {})
              if (calls !== count) throw Error('retry count')
            }
        """
        (self.cli / "test-http.ts").write_text(check, encoding="utf8")
        result = subprocess.run([shutil.which("bun"), "run", "test-http.ts"], cwd=self.cli,
                                capture_output=True, encoding="utf8", timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)

    @unittest.skipUnless(shutil.which("bun"), "缺少 Bun")
    def test_generated_bun_suite(self):
        self.fixture()
        result = subprocess.run([shutil.which("bun"), "test"], cwd=self.cli, capture_output=True,
                                encoding="utf8", timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
