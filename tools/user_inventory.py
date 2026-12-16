"""只读列出指定用户的目录、文件和删除对活动用户的影响。"""
import argparse
import hashlib
import json
from pathlib import Path

import _cli

ROOT = Path(__file__).resolve().parents[1]


def snapshot(base):
    if not base.is_dir() or base.resolve() != base:
        raise ValueError("用户目录缺失或指向别处")
    files, folders = {}, []
    digest = hashlib.sha256()

    def visit(folder):
        for path in sorted(folder.iterdir()):
            if path.is_symlink() or path.resolve() != path:
                raise ValueError(f"请先核对链接 {path.relative_to(base)}")
            name = path.relative_to(base).as_posix()
            stat = path.stat()
            digest.update(repr((name, stat.st_mode, stat.st_size, stat.st_mtime_ns)).encode())
            if path.is_dir():
                folders.append(name)
                visit(path)
            elif path.is_file():
                files[name] = stat.st_size
            else:
                raise ValueError("目录含特殊文件，不能生成安全清单")

    visit(base)
    return dict(user=base.name, directories=folders, files=files, version=digest.hexdigest())


def preview(root, user):
    if not _cli.valid_user_name(user) or user != user.strip():
        raise ValueError("请核对用户名")
    data = snapshot(root / "users" / user)
    active, _ = _cli.read_active_user(root)
    data["active"] = active == user
    data["remaining"] = sorted(p.name for p in (root / "users").iterdir()
                               if p.is_dir() and p.resolve() == p and p.name != user
                               and _cli.valid_user_name(p.name))
    data["version"] = hashlib.sha256(repr(data).encode()).hexdigest()
    return data


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--user", help=_cli.HELP_USER)
    ap.add_argument("--check", help="核对确认前的版本")
    args = ap.parse_args(argv)
    user = _cli.pick_user(args.user or "", root=ROOT)
    try:
        data = preview(ROOT, user)
        if args.check is not None and args.check != data["version"]:
            ap.error("用户清单有变化，请重新确认")
        print(json.dumps(data, ensure_ascii=False))
    except (OSError, ValueError) as exc:
        ap.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(_cli.run_cli(main))
