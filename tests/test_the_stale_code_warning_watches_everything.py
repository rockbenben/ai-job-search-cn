# -*- coding: utf-8 -*-
"""「这一页的服务还在用旧代码跑」那份监视名单，自己漏了三个文件。

`serve.py` 记下启动那一刻各文件的 mtime，之后每次 `/data.json` 比一遍，
变了就在页面上挂一条提醒。名单原来是**手写**的 8 个文件。

实测 2026-08-24：从 `serve.py` 顺着 import 走一遍，这个进程实际会加载
**11 个**仓库模块 —— 漏掉 `doctor` / `query_yield` / `archive`。三个都进了
`sys.modules`，改了不重启就是旧代码，而这份名单存在的理由正是拦这件事。

**它漏的恰恰是自己那段注释点名的那一类。** 名单上面写着：

> 顶层 import 和函数内 import 在这件事上没有区别，都要看住。

而 `export_web_data` 就是在函数里 `import doctor` 的。

## 手写的名单会漂，而且是静默地漂

`followups` / `gap_split` 2026-08-21 也是手工补进来的 —— **补一次漂一次**。
所以改成从 import 图现推（只用 `ast`，零依赖）。手写那份留作**兜底下限**：
真解析不出来时不能反而少看住几个。
"""
import ast
import pathlib
import re
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import serve  # noqa: E402

SRC = (ROOT / "tools" / "serve.py").read_text(encoding="utf-8")


def reachable() -> set:
    """这个测试自己独立走一遍 import 图 —— 不调被测的那个函数。

    调它就成了「拿实现验实现」：实现漏了，测试跟着漏。
    """
    here = ROOT / "tools"
    names = {p.stem for p in here.glob("*.py")}
    seen: set = set()

    def walk(n: str) -> None:
        if n in seen:
            return
        seen.add(n)
        f = here / (n + ".py")
        if not f.is_file():
            return
        for node in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                for a in node.names:
                    if a.name in names:
                        walk(a.name)
            elif isinstance(node, ast.ImportFrom) and node.module in names:
                walk(node.module)

    walk("serve")
    return {n + ".py" for n in seen}


class EveryLoadedModuleIsWatched(unittest.TestCase):
    def test_nothing_reachable_is_missing(self):
        missing = sorted(reachable() - set(serve._CODE_FILES))
        self.assertEqual(
            missing, [],
            f"这几个模块这个进程会加载，改了不重启就是旧代码，"
            f"而监视名单里没有：{missing}")

    def test_the_three_that_were_missing_are_in(self):
        """2026-08-24 漏的就是这三个 —— 单独钉一条，回归时报得具体。"""
        for f in ("doctor.py", "query_yield.py", "archive.py"):
            with self.subTest(f=f):
                self.assertIn(f, serve._CODE_FILES)

    def test_the_hand_written_floor_is_still_covered(self):
        """兜底下限一个都不能少 —— 现推失败时它是唯一剩下的东西。"""
        for f in serve._CODE_FLOOR:
            with self.subTest(f=f):
                self.assertIn(f, serve._CODE_FILES)

    def test_it_watches_more_than_the_floor(self):
        self.assertGreater(len(serve._CODE_FILES), len(serve._CODE_FLOOR),
                           "现推没生效 —— 名单退回手写那 8 个了")

    def test_it_only_watches_repo_modules(self):
        """标准库与第三方改不动，也不归我们管；列进来只会误报。"""
        for f in serve._CODE_FILES:
            with self.subTest(f=f):
                self.assertTrue((ROOT / "tools" / f).is_file(),
                                f"{f} 不在 tools/ 下")


class TheDerivationIsRobust(unittest.TestCase):
    def test_it_is_derived_not_hand_listed(self):
        self.assertIn("_CODE_FILES = _loaded_modules()", SRC,
                      "又改回手写名单了 —— 补一次漂一次")

    def test_walk_handles_inner_imports_cycles_and_bad_files(self):
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        with TemporaryDirectory() as tmp, patch.object(serve, "ROOT", pathlib.Path(tmp)):
            tools = pathlib.Path(tmp) / "tools"
            tools.mkdir()
            for name, src in {"serve": "import first, broken", "broken": "bad syntax!",
                              "first": "def go():\n    from nested import run",
                              "nested": "import first, json", "unused": ""}.items():
                (tools / (name + ".py")).write_text(src, encoding="utf8")
            modules = set(serve._loaded_modules())
            self.assertEqual(modules, set(serve._CODE_FLOOR) |
                             {"serve.py", "first.py", "nested.py", "broken.py"})
            (tools / "nested.py").write_text("import unused", encoding="utf8")
            self.assertIn("unused.py", serve._loaded_modules())


class TheWarningItselfIsIntact(unittest.TestCase):
    def test_one_terminal_warning_per_file_but_every_response_is_flagged(self):
        from contextlib import redirect_stderr
        from io import StringIO
        import json
        from unittest.mock import patch
        files = {"query_yield.py": 0, "archive.py": 0, "doctor.py": 0}
        with patch.object(serve, "_CODE_MTIME", files), patch.object(serve, "_STALE_WARNED", set()):
            for first in (True, False):
                stderr = StringIO()
                with redirect_stderr(stderr):
                    changed = serve.warn_if_code_changed()
                self.assertCountEqual(changed, files)
                for name in files:
                    self.assertEqual(stderr.getvalue().count(name), int(first))
                self.assertEqual(json.loads(serve.with_stale_flag(b"{}", changed))["staleCode"],
                                 sorted(files))
    def test_the_page_does_not_print_file_names(self):
        """用户对着 `_cli.py` 什么也做不了 —— 文件名留在终端那份告警里。

        `serve.py` 本身不算：那是**要他敲的命令**，不是「改过的文件」。
        所以先把那条命令摘掉再看还有没有别的 `.py`。
        """
        app = (ROOT / "web" / "src" / "App.tsx").read_text(encoding="utf-8")
        seg = app.split("snap?.staleCode?.length", 1)[1].split("</p>", 1)[0]
        self.assertIn("python tools/serve.py", seg)
        self.assertNotIn(".py", seg.replace("python tools/serve.py", ""))
        self.assertNotIn("staleCode", seg)


if __name__ == "__main__":
    unittest.main()
