"""显示 Windows 打开 HTTPS 链接的浏览器及其默认个人资料，供宿主匹配已有窗口。"""
import argparse
import json
import os
from pathlib import Path


CHROMIUM = {
    "chromehtml": ("Chrome", "Google/Chrome/User Data"),
    "msedgehtm": ("Edge", "Microsoft/Edge/User Data"),
    "bravehtml": ("Brave", "BraveSoftware/Brave-Browser/User Data"),
}


def browser_context(progid, local_data):
    family = progid.lower().split(".", 1)[0]
    if family not in CHROMIUM:
        return {"browser": "Firefox" if family.startswith("firefoxurl") else progid or None}
    browser, folder = CHROMIUM[family]
    result = {"browser": browser}
    if not local_data:
        return result
    try:
        state = json.loads((Path(local_data) / folder / "Local State").read_text(encoding="utf-8-sig"))
        profiles = state["profile"]["info_cache"]
        default = profiles["Default"]
        if isinstance(default.get("name"), str) and default["name"]:
            result.update(profileDirectory="Default", profileName=default["name"])
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass
    return result


def main(argv=None):
    argparse.ArgumentParser(description=__doc__).parse_args(argv)
    progid = ""
    if os.name == "nt":
        import winreg
        key = r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\https\UserChoice"
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as handle:
                progid = winreg.QueryValueEx(handle, "ProgId")[0]
        except OSError:
            pass
    print(json.dumps(browser_context(progid, os.environ.get("LOCALAPPDATA")), ensure_ascii=False))


if __name__ == "__main__":
    main()
