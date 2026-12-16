"""建档专用。新建与只读清点互斥，绝不重置已有用户。"""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import _cli

ROOT = Path(__file__).resolve().parents[1]
FOLDERS = ("cv", "linkedin", "diplomas", "references", "postings", "applications")
PROFILES = ("candidate", "behavioral", "interview-star", "search-queries", "hr-answers")


def create_user(root: Path, name: str):
    if not _cli.valid_user_name(name) or name != name.strip() or name.startswith("."):
        raise ValueError("请换一个不含路径和首尾空格或点的短名字")
    users = root.resolve() / "users"
    pointer = root / ".active_user"
    if users.resolve() != users:
        raise ValueError("用户目录不能重定向到其他位置")
    users.mkdir(exist_ok=True)
    target = users / name
    with _cli.file_lock(pointer):
        if target.exists() or target.is_symlink():
            raise ValueError("同名用户已存在，请用 /job-user 切换或换一个名字")
        # 在同一卷备齐所有文件后才公布目录，最后切换用户。
        with TemporaryDirectory(dir=users, prefix=".setup-") as tmp:
            stage = Path(tmp) / "new"
            for folder in ("profile", "resume", "job_scraper", "reports"):
                (stage / folder).mkdir(parents=True)
            for folder in FOLDERS:
                (stage / "documents" / folder).mkdir(parents=True)
            for key in PROFILES:
                file = key + ".md"
                (stage / "profile" / file).write_bytes((root / "profile.example" / file).read_bytes())
            (stage / "resume/main.typ").write_bytes((root / "resume/template.typ").read_bytes())
            stage.rename(target)
        try:
            _cli.atomic_write(pointer, name + "\n")
        except OSError as exc:
            raise OSError("目录已建好，切换失败，请用 /job-user 选择新用户") from exc


def inventory(base: Path):
    """仅列文件名，跳过链接和目录联接。"""
    files = {}

    def visit(folder):
        for path in sorted(folder.iterdir()):
            if path.is_symlink() or path.resolve() != path:
                continue
            if path.is_dir():
                visit(path)
            elif path.is_file():
                relative = path.relative_to(base)
                group = relative.parts[0] if len(relative.parts) > 1 else "."
                files.setdefault(group, []).append(relative.as_posix())

    if base.is_dir() and not base.is_symlink() and base.resolve() == base:
        visit(base)
    return {key: {"count": len(paths), "files": paths} for key, paths in files.items()}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--new", metavar="NAME", help="新建并切换到该用户")
    mode.add_argument("--inventory", action="store_true", help="只列材料清单")
    parser.add_argument("--user", help=_cli.HELP_USER)
    args = parser.parse_args(argv)
    try:
        if args.new is not None:
            if args.user is not None:
                parser.error("--new 不能与 --user 同用")
            create_user(ROOT, args.new)
        else:
            if not args.inventory and args.user is None:
                parser.error("请指定 --inventory 或 --new")
            user = _cli.pick_user(args.user or "", root=ROOT)
            print(json.dumps(inventory(ROOT / "users" / user / "documents"), ensure_ascii=False))
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(_cli.run_cli(main))
