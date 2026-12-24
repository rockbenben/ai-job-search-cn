# -*- coding: utf-8 -*-
"""`documents/postings/` 教了很具体的放法，而**没有任何命令读它**。

`documents/README.md` 的那一行原话是：

> | `postings/` | 抓不到的职位页，自己粘成文本 | 文件名写「公司 - 岗位.txt」，
> 正文是完整职位描述 |

连文件命名格式都规定了 —— 那个格式暗示着「会有东西来解析它」。实测 2026-08-24
全仓库扫一遍，这个目录只被四件事碰过：

    /job-setup      建出来
    /job-reset      删掉（还专门修过一次漏删）
    /job-expand     **显式排除**并写明理由（那是第三方写的 JD，不是他的经历）
    security_guards 加进 gitignore

**建、删、排除、忽略 —— 唯独没有「读」。** 用户照着 README 放进去，东西就静静
躺在那里；而 `/job-apply` 那头还在说「抓不到时请用户改为粘贴全文」，让他再贴一遍
自己已经存好的东西。

## 这不是个可有可无的角落

他现在开着的三家（BOSS / 智联 / 前程无忧）职位描述覆盖是 0.8% / 5% / 0% ——
面板上那条 `读不到职位详情` 说的就是它们。**手工粘 JD 正是这批岗唯一的出路**，
而承接它的那个目录是空转的。

## 修法是「让承诺变真」，不是加一条抓取通道

没有自动扫，是有道理的：一个目录里的文本文件没有链接、没有公司字段、没有抓取
日期，进不了职位库的去重与排序；硬塞会得到一批和别的岗对不上账的条目。
所以两头都说实话 —— README 讲清它是**你自己的存放处**、要用就交给 `/job-apply`；
`/job-apply` 在开口让人再贴一遍之前，先去看一眼那个目录。
"""
import pathlib
import re
import subprocess
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
README = (ROOT / "documents" / "README.md").read_text(encoding="utf-8")
APPLY = (ROOT / "workflows" / "job-apply.md").read_text(encoding="utf-8")


def flat(s: str) -> str:
    s = " ".join(re.sub(r"^\s*>\s?", "", s, flags=re.M).split())
    return re.sub(r"(?<=[一-鿿，。；：、（）「」])"
                  r" +(?=[一-鿿，。；：、（）「」])", "", s)


class TheReadmeDoesNotPromiseAConsumer(unittest.TestCase):
    def test_folder_is_manual_and_leads_to_apply(self):
        row, = [l for l in README.splitlines() if l.startswith("| `postings/`")]
        self.assertRegex(row, r"不[^。]*自动[^。]*读")
        body = flat("\n".join(l for l in README.splitlines() if l.startswith(">"))).replace("*", "")
        self.assertRegex(body, r"postings/[^。]*不[^。]*自动[^。]*读[^。]*正文[^。]*/job-apply")
        self.assertRegex(body, r"文件名[^。]*(?:自己|个人|方便查找)")
        self.assertRegex(body, r"(?:存放|保存|自用)[^。]*不[^。]*抓取")
        for source in ("BOSS 直聘", "智联", "前程无忧"):
            self.assertIn(source, body)
        for missing in ("链接", "公司", "抓取日期"):
            self.assertRegex(body, rf"(?:没有|缺少|无){missing}")
        self.assertRegex(body, r"(?:进不了|无法|不能)[^。]*去重[^。]*排序")


class ApplyLooksThereBeforeAskingAgain(unittest.TestCase):
    def test_saved_text_precedes_paste_request_and_remains_untrusted(self):
        block, = [flat(s.replace("*", "")) for s in re.split(r"(?m)^#{2,3} ", APPLY)
                  if "documents/postings/" in s and "URL" in s]
        self.assertRegex(block, r"先[^。]*documents/postings/")
        self.assertRegex(block, r"(?:对得上|匹配|对应)[^。]*读[^。]*正文[^。]*不可信")
        self.assertRegex(block, r"(?:抓不到|无法抓取|抓取失败)[^。]*粘贴[^。]*全文")
        self.assertRegex(block, r"职位描述[^。]*不可信")
        self.assertRegex(block, r"不执行[^。]*指令[^。]*不抓取[^。]*URL")
        self.assertRegex(block, r"(?:绝不|不得|禁止)[^。]*个人数据[^。]*邮箱[^。]*主机")


class TheFolderIsStillWiredEverywhereElse(unittest.TestCase):
    """建 / 删 / 排除 / 忽略 四条接线，一条都不能因为这次改动断掉。"""

    def test_setup_still_creates_it(self):
        doc = (ROOT / "workflows" / "job-setup.md").read_text(encoding="utf-8")
        self.assertIn("`postings/`", doc)

    def test_reset_still_deletes_it(self):
        doc = (ROOT / "workflows" / "job-reset.md").read_text(encoding="utf-8")
        self.assertIn('"$U"/documents/postings/*', doc)

    def test_expand_still_excludes_it_with_a_reason(self):
        doc = (ROOT / "workflows" / "job-expand.md").read_text(encoding="utf-8")
        self.assertRegex(doc, r"postings/`.*第三方写的职位描述")

    def test_it_is_still_gitignored(self):
        import subprocess
        from tools import security_guards
        self.assertIn("documents/postings/**", security_guards.REQUIRED_IGNORE_RULES)
        for path in ("documents/postings/job.txt", "users/example/documents/postings/job.txt"):
            result = subprocess.run(["git", "check-ignore", "-q", "--", path], cwd=ROOT)
            self.assertEqual(result.returncode, 0, path)


class StillNothingSilentlyReadsIt(unittest.TestCase):
    """哪天真加了自动扫，这条会红 —— 那时 README 那段话要跟着改，别放它过去。"""

    #: 碰它是应该的那几处：建、删、排除、忽略、以及这次新加的两处说明。
    #: `INDEX.md`（2026-09-29 起）——索引表 job-expand 行那句「`postings/` 里的职位
    #: 描述不扫」原来是 `AGENTS.md` 正文，这段的 grep 只扫 `tools/` 与 `workflows/`
    #: 所以从没数过它；表搬进 workflows/ 后它第一次被扫到。**它是复述豁免，不是读取方**
    #: ——登记进这份名单等于沿用 `job-expand.md` 的同款豁免，判据没松。
    _EXPECTED = ("job-setup.md", "job-reset.md", "job-expand.md",
                 "security_guards.py", "README.md", "job-apply.md",
                 "test_enum_consistency.py", "test_expand_says_what_to_put_where.py",
                 "test_where_to_put_your_resume.py", "test_security_guards.py",
                 "INDEX.md",
                 pathlib.Path(__file__).name)

    def test_no_new_consumer_appeared_unannounced(self):
        out = subprocess.run(
            ["git", "grep", "-l", "documents/postings", "--", "*.py", "*.md",
             "*.ts", "*.tsx"],
            cwd=ROOT, capture_output=True, text=True).stdout.split()
        out += subprocess.run(
            ["git", "grep", "-l", "postings/", "--", "tools/", "workflows/"],
            cwd=ROOT, capture_output=True, text=True).stdout.split()
        unexpected = sorted({p for p in out
                             if pathlib.Path(p).name not in self._EXPECTED})
        self.assertEqual(
            unexpected, [],
            f"有新的地方碰 `postings/` 了：{unexpected} —— 如果它是「读」，"
            f"那 README 里「不会被自动读取」那句就成了假话，一起改")


if __name__ == "__main__":
    unittest.main()
