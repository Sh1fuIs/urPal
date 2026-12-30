"""Autopilot: apps the user trusts, where urPal acts without showing approval cards.

The app list comes from task history (what urPal has actually worked in), with the web and desktop
versions of an app merged into one card. It's rebuilt at most once an hour, or when the user asks.
"""
import json
import re
import time
from urllib.parse import urlsplit

import answer_memory
import folders

SCAN_EVERY = 3600

# Different names for the same app, all mapped to one id. Web addresses and desktop programs both land here.
ALIASES = {
    "whatsapp": ("WhatsApp", ("whatsapp", "whatsapp beta", "whatsapp.root", "web.whatsapp.com", "wa.me", "whatsapp.com")),
    "gmail": ("Gmail", ("gmail", "mail.google.com", "google mail", "gmail.com", "email", "e-mail")),
    "youtube": ("YouTube", ("youtube", "youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be", "music.youtube.com")),
    "discord": ("Discord", ("discord", "discord.com", "discordapp.com")),
    "telegram": ("Telegram", ("telegram", "telegram desktop", "web.telegram.org", "t.me")),
    "instagram": ("Instagram", ("instagram", "instagram.com")),
    "powershell": ("PowerShell", ("powershell", "windows powershell", "pwsh")),
    "python": ("Python", ("python", "pythonw")),
    "files": ("Files", ("files", "file explorer", "explorer")),
    "notepad": ("Notepad", ("notepad", "untitled - notepad")),
    "word": ("Word", ("word", "microsoft word", "winword")),
    "excel": ("Excel", ("excel", "microsoft excel")),
    "spotify": ("Spotify", ("spotify", "open.spotify.com", "spotify.com")),
    "chrome": ("Chrome", ("chrome", "google chrome")),
    "edge": ("Edge", ("msedge", "microsoft edge", "edge")),
    "vscode": ("VS Code", ("code", "visual studio code", "vs code")),
}
LOOKUP = {name: ident for ident, (_, names) in ALIASES.items() for name in names}
BROWSERS = {"chrome", "msedge", "firefox", "brave", "opera", "vivaldi"}
# What each kind of approval card is about, when it isn't about a window.
ACTION_APPS = {"powershell": "powershell", "python": "python", "whatsapp": "whatsapp", "gmail": "gmail", "files": "files"}
KINDS = {"powershell": "commands", "python": "scripts", "files": "create, edit, delete"}


def canon(raw):
    """(id, label) for an app name, program name or web address; None if there's nothing to go on."""
    text = str(raw or "").strip()
    if not text:
        return None
    name = text.casefold().removesuffix(".exe")
    if "://" in name:
        name = urlsplit(name).netloc
    name = name.removeprefix("www.")
    if name in LOOKUP:
        ident = LOOKUP[name]
        return ident, ALIASES[ident][0]
    for alias, ident in LOOKUP.items():
        if "." in alias and (name == alias or name.endswith("." + alias)):
            return ident, ALIASES[ident][0]
    ident = re.sub(r"[^a-z0-9]+", "-", name).strip("-")[:40]
    if not ident:
        return None
    label = text if "." not in text else name
    return ident, label[:40]


def from_window(title, program=""):
    """The app a window belongs to. In a browser that's the site, read from the tab title."""
    program = str(program or "").casefold().removesuffix(".exe")
    parts = [p.strip() for p in str(title or "").split(" - ") if p.strip()]
    if program in BROWSERS:
        for part in reversed(parts[:-1] or parts):
            found = canon(part)
            if found and found[0] in ALIASES:
                return found
        return canon(parts[-2]) if len(parts) >= 2 else canon(program)
    if program:
        found = canon(program)
        if found and found[0] in ALIASES:
            return found
    # A window title usually ends with the app's name ("notes.txt - Notepad").
    return canon(parts[-1]) if parts else canon(program)


def from_action(result, details):
    """Which app a history entry was in, and whether it was the web version."""
    details = details if isinstance(details, dict) else {}
    result = str(result or "")
    if details.get("autopilot"):
        app = details.get("app")
        return (app, details.get("label") or app, "app") if app else None
    if details.get("url"):
        found = canon(details["url"])
        return (*found, "web") if found else None
    if result.startswith("Ran PowerShell"):
        return "powershell", "PowerShell", "commands"
    if result.startswith("Ran Python"):
        return "python", "Python", "scripts"
    if "WhatsApp" in result:
        return "whatsapp", "WhatsApp", "app"
    if result.startswith("Sent an email"):
        return "gmail", "Gmail", "web"
    if result.startswith(("Changed ", "Created ")):
        return "files", "Files", "create, edit, delete"
    if details.get("app"):
        found = canon(details["app"])
        return (*found, "app") if found else None
    if details.get("link"):
        found = canon(details["link"])
        return (*found, "web") if found else None
    for prefix in ("Typed into ", "Pressed ", "Clicked "):
        if result.startswith(prefix):
            window = details.get("window") or result.removeprefix(prefix)
            found = from_window(window, details.get("program", ""))
            return (*found, "app") if found else None
    return None


def scan():
    """Rebuild the app list from task history and save it with the time of the scan."""
    with answer_memory.database() as db:
        rows = db.execute("SELECT request, result, details, created FROM action_history ORDER BY id DESC LIMIT 3000").fetchall()
    apps = {}
    for row in rows:
        try:
            details = json.loads(row["details"] or "{}")
        except ValueError:
            details = {}
        found = from_action(row["result"], details)
        if not found:
            continue
        ident, label, kind = found
        app = apps.setdefault(ident, {"id": ident, "label": label, "kinds": set(), "requests": set(), "last": 0})
        app["kinds"].add(kind)
        app["requests"].add(row["request"])
        app["last"] = max(app["last"], row["created"] or 0)
    listed = []
    for app in apps.values():
        kinds = app["kinds"]
        kind = KINDS.get(app["id"]) or ("app + web" if {"app", "web"} <= kinds else "web" if "web" in kinds else "app")
        listed.append({"id": app["id"], "label": app["label"], "kind": kind, "tasks": len(app["requests"]), "last": app["last"]})
    listed.sort(key=lambda a: (-a["tasks"], -a["last"], a["label"].casefold()))
    answer_memory.set_setting("autopilot_apps", json.dumps(listed))
    answer_memory.set_setting("autopilot_scanned", str(int(time.time())))
    return listed


def trusted():
    try:
        return set(json.loads(answer_memory.setting("autopilot_trusted", "[]")))
    except ValueError:
        return set()


def set_trust(ident, on):
    ident = str(ident or "")[:40]
    if not re.fullmatch(r"[a-z0-9-]+", ident):
        raise ValueError("Choose an app.")
    ids = trusted()
    if on:
        ids.add(ident)
    else:
        ids.discard(ident)
    answer_memory.set_setting("autopilot_trusted", json.dumps(sorted(ids)))
    return state()


def state(force=False):
    """The cards for the Autopilot tab. Scans if asked, or if the last scan is an hour old."""
    scanned = int(answer_memory.setting("autopilot_scanned", "0") or 0)
    if force or time.time() - scanned >= SCAN_EVERY:
        apps = scan()
        scanned = int(time.time())
    else:
        try:
            apps = json.loads(answer_memory.setting("autopilot_apps", "[]"))
        except ValueError:
            apps = scan()
    ids = trusted()
    known = {a["id"] for a in apps}
    # A trusted app stays listed even if its history was cleared, so it can be switched off.
    apps = apps + [{"id": i, "label": ALIASES.get(i, (i,))[0], "kind": "app", "tasks": 0, "last": 0} for i in sorted(ids - known)]
    return {"apps": [dict(a, trusted=a["id"] in ids) for a in apps], "scanned": scanned, "next": scanned + SCAN_EVERY,
            "folders": folders.trusted()}


def approval_app(action, window="", program=""):
    """(id, label) of the app an approval card is about, or None."""
    if action in ACTION_APPS:
        ident = ACTION_APPS[action]
        return ident, ALIASES[ident][0]
    if window or program:
        return from_window(window, program)
    return None


# Fast urPal has no Autopilot tab, but it reads the settings an older version left behind: WhatsApp on Autopilot there sent from
# Fast with no card, and nothing in Fast could switch it off. So an app counts as trusted only once there's a switch.
SWITCH = False


def is_trusted(app):
    return SWITCH and bool(app) and app[0] in trusted()
