"""What the island's library shows: Gemini usage, connections, saved contacts and memories, task history.

Keys never leave this module: the page only ever sees the last four characters.
"""
import ctypes
import datetime
import re
import winreg
from ctypes import wintypes
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import agent
import answer_memory

# Google doesn't tell apps how much free quota is left, so the bar is Jarvis's own count of requests
# against a typical free-tier daily budget. The free quota resets at midnight Pacific time.
DAILY_ESTIMATE = 250
KEY_FILES = {"main": "api_key.txt", "backup": "api_key_backup.txt"}


def pacific_offset(utc):
    """Hours from UTC to US Pacific time (daylight saving from the 2nd Sunday of March to the 1st of November)."""
    def sunday(month, nth):
        first = datetime.datetime(utc.year, month, 1, tzinfo=datetime.timezone.utc)
        return first + datetime.timedelta(days=(6 - first.weekday()) % 7 + 7 * (nth - 1))
    summer = sunday(3, 2) + datetime.timedelta(hours=10) <= utc < sunday(11, 1) + datetime.timedelta(hours=9)
    return -7 if summer else -8


def quota_day():
    utc = datetime.datetime.now(datetime.timezone.utc)
    return (utc + datetime.timedelta(hours=pacific_offset(utc))).date().isoformat()


def reset_time():
    """When today's free quota resets, in the PC's local time (e.g. '13:30')."""
    utc = datetime.datetime.now(datetime.timezone.utc)
    offset = pacific_offset(utc)
    pacific = utc + datetime.timedelta(hours=offset)
    midnight = datetime.datetime.combine(pacific.date() + datetime.timedelta(days=1), datetime.time(),
                                         tzinfo=datetime.timezone.utc) - datetime.timedelta(hours=offset)
    return midnight.astimezone().strftime("%H:%M")


def count_request(key, limited_model=""):
    """Called by agent.gemini for every request (and with the model name when a daily limit is hit)."""
    slot = "backup" if key and key == agent.read_key(KEY_FILES["backup"]) and key != agent.read_key(KEY_FILES["main"]) else "main"
    try:
        answer_memory.count_request(quota_day(), slot, limited_model)
    except Exception:  # usage counting must never break a task
        pass


def quota():
    used = answer_memory.usage(quota_day())
    main = used.get("main", {"requests": 0, "limited": []})
    backup = used.get("backup", {"requests": 0, "limited": []})
    return {"requests": main["requests"] + backup["requests"], "estimate": DAILY_ESTIMATE,
            "resets": reset_time(), "limited": sorted(set(main["limited"] + backup["limited"])),
            "backup_ready": bool(agent.read_key(KEY_FILES["backup"]))}


def masked(name):
    key = agent.read_key(name)
    return {"set": bool(key), "ends": key[-4:] if len(key) >= 12 else ""}


def check_key(key):
    """'ok', 'invalid' or 'offline'. Listing models doesn't use any of the free quota."""
    request = Request("https://generativelanguage.googleapis.com/v1beta/models?pageSize=1",
                      headers={"x-goog-api-key": key})
    try:
        with urlopen(request, timeout=15):
            return "ok"
    except HTTPError as error:
        return "invalid" if error.code in (400, 401, 403) else "offline"
    except (URLError, TimeoutError, OSError):
        return "offline"


def save_key(slot, key):
    key = key.strip()
    if slot not in KEY_FILES:
        raise ValueError("Unknown key.")
    if slot == "backup" and not key:
        target = key_path("backup")
        if target.exists():
            target.write_text("", encoding="utf-8")
        return "Backup key removed."
    if not re.fullmatch(r"[A-Za-z0-9_\-]{20,100}", key):
        raise ValueError("That doesn't look like a Gemini API key. Copy it again from Google AI Studio.")
    state = check_key(key)
    if state == "invalid":
        raise ValueError("Google didn't accept that key. Check you copied all of it.")
    if state == "offline":
        raise ValueError("Couldn't reach Google to check the key. Check your internet and try again.")
    path = key_path(slot)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(key, encoding="utf-8")
    return ("Main" if slot == "main" else "Backup") + " key saved. Jarvis uses it from the next request."


def key_path(slot):
    """Where a key lives: next to the app if the portable copy keeps one there, otherwise %LOCALAPPDATA%\\Jarvis."""
    portable = agent.ROOT / "backend" / KEY_FILES[slot]
    if portable.exists() and portable.read_text(encoding="utf-8-sig").strip():
        return portable
    return agent.DATA / KEY_FILES[slot]


def registered(protocol):
    try:
        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, protocol))
        return True
    except OSError:
        return False


def default_browser():
    """The browser Windows opens https links with (asked of Windows itself, not read from the registry)."""
    names = {"chrome": "Chrome", "msedge": "Edge", "firefox": "Firefox", "brave": "Brave", "opera": "Opera", "vivaldi": "Vivaldi"}
    query = ctypes.windll.shlwapi.AssocQueryStringW
    query.argtypes = [ctypes.c_uint, ctypes.c_uint, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.LPWSTR,
                      ctypes.POINTER(wintypes.DWORD)]
    size = wintypes.DWORD(520)
    found = ctypes.create_unicode_buffer(520)
    if query(0, 2, "https", "open", found, ctypes.byref(size)) != 0:  # ASSOCSTR_EXECUTABLE
        return ""
    program = found.value.casefold()
    return next((label for name, label in names.items() if name in program), "your browser")


def connections():
    browser = default_browser()
    return {
        "keys": {"main": masked(KEY_FILES["main"]), "backup": masked(KEY_FILES["backup"])},
        "apps": [
            {"id": "whatsapp", "name": "WhatsApp", "ok": registered("whatsapp"),
             "detail": "App installed" if registered("whatsapp") else "Not installed · Jarvis uses WhatsApp Web"},
            {"id": "gmail", "name": "Gmail", "ok": bool(browser),
             "detail": f"Opens in {browser}" if browser else "No default browser found"},
            {"id": "microphone", "name": "Microphone", "ok": False, "detail": "Coming with voice"},
        ],
        "contacts": answer_memory.contacts(),
        "memories": answer_memory.memories(),
    }


def handle(payload):
    """One library request from the page. Returns (status code, JSON-ready result)."""
    action = payload.get("action")
    text = lambda name, limit: str(payload.get(name) or "")[:limit]
    try:
        if action == "info":
            return 200, {"quota": quota(), "connections": connections()}
        if action == "quota":
            return 200, quota()
        if action == "history":
            return 200, {"tasks": answer_memory.task_history(text("query", 200))}
        if action == "set_key":
            return 200, {"message": save_key(text("slot", 10), text("key", 200))}
        if action == "test_key":
            key = agent.read_key(KEY_FILES.get(text("slot", 10), "api_key.txt"))
            state = check_key(key) if key else "missing"
            return 200, {"state": state}
        if action == "add_contact":
            app, alias, address = text("app", 20), text("alias", 60).strip(), text("address", 320).strip()
            if app not in ("whatsapp", "gmail") or not alias or not address:
                raise ValueError("Give the contact a name and a number or email.")
            if app == "whatsapp" and not agent.whatsapp_phone(address):
                raise ValueError("Use the full number with country code, like +91 98765 43210.")
            if app == "gmail" and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", address):
                raise ValueError("That email address doesn't look right.")
            answer_memory.remember_contact(app, alias, agent.whatsapp_phone(address) if app == "whatsapp" else address)
            return 200, {"contacts": answer_memory.contacts()}
        if action == "delete_contact":
            answer_memory.forget_contact(text("app", 20), text("alias", 60))
            return 200, {"contacts": answer_memory.contacts()}
        if action == "add_memory":
            answer_memory.add_memory(text("note", 400))
            return 200, {"memories": answer_memory.memories()}
        if action == "delete_memory":
            if type(payload.get("id")) is not int:
                raise ValueError("Choose a note.")
            answer_memory.forget_memory(payload["id"])
            return 200, {"memories": answer_memory.memories()}
    except ValueError as error:
        return 400, {"message": str(error)}
    return 400, {"message": "Unknown request."}
