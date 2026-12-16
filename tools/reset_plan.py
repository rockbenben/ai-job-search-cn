"""生成重置预览或复核版本，不执行重置。"""
import argparse
import hashlib
import json
from pathlib import Path

import _cli
from setup_user import FOLDERS as DOCUMENTS
from user_inventory import snapshot

ROOT = Path(__file__).resolve().parents[1]
SCOPES = ("profile", "documents", "all")
PROFILES = ("candidate.md", "behavioral.md", "interview-star.md", "search-queries.md")


def plan(base, scope):
    if scope not in SCOPES:
        raise ValueError("请指定重置范围")
    data = snapshot(base)
    replace, remove, keep = [], [], []
    for path in data["files"]:
        parts = path.split("/")
        if scope != "documents" and len(parts) == 2 and parts[0] == "profile" and parts[1] in PROFILES:
            replace.append(path)
        elif (scope != "profile" and len(parts) >= 3 and parts[0] == "documents"
              and parts[1] in DOCUMENTS):
            remove.append(path)
        else:
            keep.append(path)
    token = hashlib.sha256(repr((base.name, scope, data["version"], replace, remove)).encode()).hexdigest()
    return dict(user=base.name, scope=scope, replace=replace, remove=remove, keep=keep,
                directories=data["directories"], version=token)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--user", help=_cli.HELP_USER)
    ap.add_argument("--scope", choices=SCOPES)
    ap.add_argument("--check", help="核对预览版本")
    args = ap.parse_args(argv)
    user = _cli.pick_user(args.user or "", root=ROOT)
    try:
        data = plan(ROOT / "users" / user, args.scope)
        if args.check is not None and data["version"] != args.check:
            ap.error("清单或范围已变化，请重新确认")
        print(json.dumps(data, ensure_ascii=False))
    except (ValueError, OSError) as exc:
        ap.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(_cli.run_cli(main))
