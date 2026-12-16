"""Low-frequency checks for Liepin's anonymous channel only."""
import argparse
from contextlib import nullcontext
import datetime as dt
import json
import re
import subprocess
import time

import _cli
import portal_budget as pb
from file_lock import file_lock

SITE = "猎聘"
CHANNEL = pb.channel_of(SITE, "cli")


def status(data, now):
    row = data.get(SITE) or {}
    if not isinstance(row, dict):
        return None
    state = pb.block_state(data, SITE, now, "cli")
    if state["why"] in (pb.UNREADABLE_WHY, pb.UNREADABLE_BUDGET_WHY):
        return None
    result = row.get("health") or {}
    if not isinstance(result, dict):
        return None
    info = {"last": result.get("last", ""), "message": result.get("message", ""), "next": ""}
    if state["blocked"]:
        hits = []
        for event in reversed(pb.block_log(data, CHANNEL)):
            if event.get("act") == "clear":
                break
            if event.get("act") == "hit":
                hits.append(event.get("at"))
        try:
            last = dt.datetime.fromisoformat(hits[0] if hits else row["blocks"]["cli"]["since"])
            if last.tzinfo:
                last = last.astimezone().replace(tzinfo=None)
            delay = 24 * min(3, max(1, len(hits)))
            info["next"] = (last + dt.timedelta(hours=delay)).isoformat(timespec="seconds")
        except (KeyError, ValueError, TypeError, OverflowError):
            return None
    return info


def _request(*args):
    script = pb.ROOT / ".agents/skills/liepin-search/cli/src/cli.ts"
    try:
        proc = subprocess.run(["node", str(script), *args, "--format", "json"],
                              capture_output=True, timeout=35, encoding="utf-8")
        obj = json.loads(proc.stderr if proc.returncode else proc.stdout)
        if isinstance(obj, dict):
            return {"code": obj.get("code", "ERROR")} if proc.returncode else obj
    except (OSError, ValueError, subprocess.TimeoutExpired):
        pass
    return {}


def _failure(label, obj):
    if obj.get("code") == "RATE_LIMITED":
        return label + "被限流"
    if obj.get("code") in ("CAPTCHA", "VERIFY_REQUIRED"):
        return label + "需要本人验证"
    return label + "未能确认正常"


def _test(user, token, previous, guard):
    search = _request("search", "-q", "后端开发", "-l", "北京", "--limit", "3")
    rows = search.get("results")
    if not isinstance(rows, list) or not rows or not isinstance(rows[0], dict):
        return False, _failure("搜索", search)
    url = str(rows[0].get("url"))
    if not re.fullmatch(r"https://www\.liepin\.com/(job|a)/[0-9]+\.shtml", url):
        return False, "搜索结果缺少有效的职位链接"
    time.sleep(pb.gap_for("fetch"))
    with guard, file_lock(pb.path_for(user)):
        data, stamp = pb.load_stamped(user)
        now = dt.datetime.now()
        if (data.get(SITE, {}).get("checking") != token or
                previous != pb.block_log(data, CHANNEL) or
                not pb.check(data, CHANNEL, now, probe=True)[0]):
            return False, "搜索成功，详情检测与其他请求冲突"
        pb.note(data, CHANNEL, 1, now, "fetch")
        pb.save(user, data, expect=stamp)
    detail = _request("detail", url)
    body = detail.get("description")
    if (not isinstance(body, str) or len(re.findall(r"[一-龥a-zA-Z]", body)) < 12
            or re.search(r"�|安全验证|滑动验证|访问过于频繁|<html", body, re.I)):
        return False, _failure("搜索成功，详情", detail)
    return True, "搜索和职位详情均正常"


def run(user, manual=False, guard=nullcontext()):
    """Claim a short lease across processes. Never hold the budget lock during I/O to Liepin."""
    if not manual and (SITE in pb.switched_off(user) or not pb.path_for(user).exists()):
        return None
    with guard, file_lock(pb.path_for(user)):
        data, stamp = pb.load_stamped(user)
        now = dt.datetime.now()
        info = status(data, now)
        if info is None:
            return {"ok": False, "error": "猎聘暂停记录无法读取，请先检查记录"}
        if not manual and (not info["next"] or info["next"] > now.isoformat()):
            return None
        row = data.setdefault(SITE, {"actions": []})
        if row.get("checking", "") > (now - dt.timedelta(minutes=2)).isoformat():
            return {"ok": False, "error": "猎聘正在检测中"}
        ok, why = pb.check(data, CHANNEL, now, probe=True)
        if not ok:
            return {"ok": False, "error": why}
        row.setdefault("actions", [])
        previous = pb.block_log(data, CHANNEL)
        token = row["checking"] = now.isoformat()
        pb.note(data, CHANNEL, 1, now, "fetch")
        pb.save(user, data, expect=stamp)

    healthy, message = _test(user, token, previous, guard)
    with guard, file_lock(pb.path_for(user)):
        data, stamp = pb.load_stamped(user)
        row = data.get(SITE, {})
        if row.get("checking") != token:
            return {"ok": False, "error": "检测已超时，请刷新查看"}
        row.pop("checking")
        if previous != pb.block_log(data, CHANNEL):
            pb.save(user, data, expect=stamp)
            return {"ok": False, "error": "检测期间猎聘状态已改变，请刷新查看"}
        now = dt.datetime.now()
        if healthy:
            pb.clear(data, CHANNEL, now)
        elif info["next"] or "限流" in message or "本人验证" in message:
            pb.block(data, CHANNEL, message, now)
        row["health"] = {"last": now.isoformat(timespec="seconds"), "message": message}
        pb.save(user, data, expect=stamp)
        return {"ok": True, "healthy": healthy, "message": message}


def main(argv=None):
    parser = argparse.ArgumentParser(description="立即检测猎聘搜索和职位详情，成功后恢复免登录接口")
    parser.add_argument("--user", help=_cli.HELP_USER)
    args = parser.parse_args(argv)
    result = run(_cli.pick_user(args.user or "", root=pb.ROOT), manual=True)
    print(result.get("message") or result["error"])
    return 0 if result.get("healthy") else 1


if __name__ == "__main__":
    raise SystemExit(_cli.run_cli(main))
