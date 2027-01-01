"""What the island's library shows: Gemini usage, connections, saved contacts and memories, task history.

Keys never leave this module: the page only ever sees the last four characters.
"""
import ctypes
import hashlib
import ssl
import subprocess
import sys
import json
import os
import sqlite3
import datetime
import re
import threading
import time
import webbrowser
import winreg
from concurrent.futures import ThreadPoolExecutor
from ctypes import wintypes
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from urllib.parse import urlsplit

import agent
import chrome_agents
import chrome_bridge
import remote
import answer_memory
import autopilot
import folders
import past_tasks

# Google doesn't tell apps how much free quota is left, so the bar is urPal's own count of requests
# against a typical free-tier daily budget. The free quota resets at midnight Pacific time.
DAILY_ESTIMATE = 250
KEY_FILES = {"main": "api_key.txt", "backup": "api_key_backup.txt"}
CHECKUP_WAIT = 20  # seconds each model gets to answer a real-sized step during a check-up
# How a check-up ranks what it found: answering models first (best score first), unusable ones last.
CHECKUP_RANK = {"ok": 0, "slow": 1, "busy": 2, "quota": 3, "unavailable": 4, "key": 5, "offline": 5}
# Lite models answer quicker but are weaker at long, many-step tasks. In a check-up they count as this many
# seconds slower, so a full Flash model wins a small difference and a Lite model only wins when it's clearly faster.
LITE_HANDICAP = 3.0


def checkup_score(result):
    """Lower is better: the seconds a model took to answer, plus the handicap if it's a Lite model."""
    return result["seconds"] + (LITE_HANDICAP if "lite" in result["model"] else 0)


def checkup_order(results):
    """Best first: answering models by score, then too slow, busy, out of quota and not offered, in the
    built-in order within each group."""
    return sorted(results, key=lambda r: (CHECKUP_RANK[r["state"]], checkup_score(r) if r["state"] == "ok" else 0))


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


def checkup_request():
    """What a check-up sends: one real urPal step (its instructions, every tool, a short question), so the times
    match real use; a tiny "OK" says little about how a model copes with that. No names, paths or memories."""
    system = agent.SYSTEM.format(today=datetime.date.today().strftime("%A %d %B %Y"), user="user",
                                 home="C:\\Users\\user")
    return {"systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": "What is 2+2?"}]}],
            "tools": [{"functionDeclarations": agent.TOOLS}], "generationConfig": {"temperature": 0.2}}


def checkup():
    """Sends one real-sized step (see checkup_request) to every Gemini model with the main key, at the same time,
    and puts the models in order of speed and capability (see checkup_score): the best is used first from then
    on. Costs one request per model."""
    key = agent.read_key(KEY_FILES["main"])
    if not key:
        raise ValueError(agent.NO_KEY)
    body = json.dumps(checkup_request()).encode()

    def probe(model):
        started = time.time()
        request = Request(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                          data=body, headers={"Content-Type": "application/json", "x-goog-api-key": key})
        try:
            with urlopen(request, timeout=CHECKUP_WAIT) as response:
                response.read()
        except HTTPError as error:
            daily = False
            if error.code == 429:
                try:
                    daily = b"PerDay" in error.read()
                except OSError:
                    pass
            state = {429: "quota", 400: "unavailable", 404: "unavailable", 401: "key", 403: "key"}.get(error.code, "busy")
            return {"model": model, "state": state, "seconds": None, "daily": daily}
        except (TimeoutError, URLError, OSError) as error:
            timed_out = isinstance(error, TimeoutError) or isinstance(getattr(error, "reason", None), TimeoutError)
            return {"model": model, "state": "slow" if timed_out else "offline", "seconds": None}
        count_request(key)
        return {"model": model, "state": "ok", "seconds": round(time.time() - started, 1)}

    with ThreadPoolExecutor(max_workers=len(agent.CANDIDATES)) as pool:
        results = list(pool.map(probe, agent.CANDIDATES))
    if all(r["state"] == "offline" for r in results):
        raise ValueError("Couldn't reach Google. Check your internet and try again.")
    if all(r["state"] in ("key", "offline") for r in results):
        raise ValueError("Google didn't accept your key. Add it again in Settings, Keys.")
    results = checkup_order(results)
    now = time.time()
    for r in results:
        skip = {"slow": agent.OVERLOAD_SKIP, "busy": agent.OVERLOAD_SKIP, "unavailable": 1800,
                "quota": 1800 if r.get("daily") else 120}.get(r["state"])
        if skip:
            agent.BUSY_UNTIL[r["model"]] = now + skip
        else:
            agent.BUSY_UNTIL.pop(r["model"], None)
    answered = [r for r in results if r["state"] == "ok"]
    chosen = answered[0]["model"] if answered else ""
    fastest = min(answered, key=lambda r: r["seconds"])["model"] if answered else ""
    if chosen:
        answer_memory.set_setting("model_order", json.dumps([r["model"] for r in results]))
    return {"results": [{k: r[k] for k in ("model", "state", "seconds")} for r in results],
            "chosen": chosen, "fastest": fastest, "handicap": LITE_HANDICAP}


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
    # Older keys look like AIza…; newer ones like AQ.Ab8…, with dots.
    if not re.fullmatch(r"[A-Za-z0-9._\-]{20,200}", key):
        raise ValueError("That doesn't look like a Gemini API key. Copy it again from Google AI Studio.")
    state = check_key(key)
    if state == "invalid":
        raise ValueError("Google didn't accept that key. Check you copied all of it.")
    if state == "offline":
        raise ValueError("Couldn't reach Google to check the key. Check your internet and try again.")
    path = key_path(slot)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(key, encoding="utf-8")
    return ("Main" if slot == "main" else "Backup") + " key saved. urPal uses it from the next request."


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


def browser_program():
    """The program Windows opens https links with (asked of Windows itself, not read from the registry), or ""."""
    query = ctypes.windll.shlwapi.AssocQueryStringW
    query.argtypes = [ctypes.c_uint, ctypes.c_uint, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.LPWSTR,
                      ctypes.POINTER(wintypes.DWORD)]
    size = wintypes.DWORD(520)
    found = ctypes.create_unicode_buffer(520)
    if query(0, 2, "https", "open", found, ctypes.byref(size)) != 0:  # ASSOCSTR_EXECUTABLE
        return ""
    return found.value


def default_browser():
    """The name of the browser Windows opens https links with."""
    names = {"chrome": "Chrome", "msedge": "Edge", "firefox": "Firefox", "brave": "Brave", "opera": "Opera", "vivaldi": "Vivaldi"}
    program = browser_program().casefold()
    if not program:
        return ""
    return next((label for name, label in names.items() if name in program), "your browser")


EXTENSION = Path(__file__).resolve().parents[1] / "extension"
# urPal for Chrome's page on the Chrome Web Store. Empty until it's published there: the Connect Chrome card then shows
# only the steps for adding it from urPal's own folder.
CHROME_STORE = ""


def connect_chrome():
    """Where the extension is, for Chrome's Load unpacked. (Chrome won't let other programs open its Extensions page,
    so the island shows the address for the user to paste.)"""
    if not (EXTENSION / "manifest.json").exists():
        return {"ok": False, "error": "The extension folder is missing. Reinstall urPal."}
    return {"ok": True, "folder": str(EXTENSION), "store": CHROME_STORE, "version": chrome_bridge.folder_version()}


def connections():
    browser = default_browser()
    return {
        "keys": {"main": masked(KEY_FILES["main"]), "backup": masked(KEY_FILES["backup"])},
        "apps": [
            {"id": "whatsapp", "name": "WhatsApp", "ok": registered("whatsapp"),
             "detail": "App installed" if registered("whatsapp") else "Not installed · urPal uses WhatsApp Web"},
            {"id": "gmail", "name": "Gmail", "ok": bool(browser),
             "detail": f"Opens in {browser}" if browser else "No default browser found"},
            {"id": "chrome", "name": "Chrome", "ok": chrome_bridge.connected(),
             "detail": "Connected · urPal browses in its own background tabs" if chrome_bridge.connected()
             else "Not connected · urPal uses screenshots instead", "version": chrome_bridge.running_version(),
             "old": chrome_agents.too_old(), "updating": chrome_agents.updating()},  # for the Connect Chrome card
            {"id": "microphone", "name": "Microphone", "ok": False, "detail": "Coming with voice"},
        ],
        "contacts": answer_memory.contacts(),
        "memories": answer_memory.memories(),
        "settings": {"weather": answer_memory.setting("weather", "on") == "on",
                     "updates": answer_memory.setting("updates", "on") == "on",
                     "checkup": answer_memory.setting("checkup", "on") == "on",
                     "work_style": agent.work_style(), "folder": str(folders.urpal_folder()),
                     "agents": 1 if answer_memory.setting("agent_mode", "auto") == "off" else 2},
        "remote": remote.info(),
    }


class PowerStatus(ctypes.Structure):
    _fields_ = [("ACLineStatus", ctypes.c_ubyte), ("BatteryFlag", ctypes.c_ubyte), ("BatteryLifePercent", ctypes.c_ubyte),
                ("SystemStatusFlag", ctypes.c_ubyte), ("BatteryLifeTime", wintypes.DWORD), ("BatteryFullLifeTime", wintypes.DWORD)]


def battery():
    """{percent, charging, plugged} for laptops, None on PCs without a battery."""
    status = PowerStatus()
    if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(status)):
        return None
    if status.BatteryFlag & 128 or status.BatteryLifePercent > 100:  # no system battery / unknown
        return None
    plugged = status.ACLineStatus == 1
    return {"percent": status.BatteryLifePercent, "plugged": plugged,
            "charging": bool(status.BatteryFlag & 8) or (plugged and status.BatteryLifePercent < 100)}


# wttr.in weather codes grouped into the few looks the island animates.
WEATHER_KINDS = {
    "clear": {113}, "partly": {116}, "cloudy": {119, 122}, "fog": {143, 248, 260},
    "thunder": {200, 386, 389, 392, 395},
    "snow": {179, 182, 185, 227, 230, 281, 284, 311, 314, 317, 320, 323, 326, 329, 332, 335, 338, 350, 362, 365, 368,
             371, 374, 377},
}
WEATHER_TTL = 30 * 60
weather_cache = {"at": 0.0, "value": None}
weather_lock = threading.Lock()


def weather():
    """Current weather near this PC, from wttr.in (no key; location comes from the PC's internet address).
    Cached for 30 minutes; after a failure it waits 5 minutes before trying again. None when unavailable
    or switched off in Connections."""
    if answer_memory.setting("weather", "on") != "on":
        return None
    with weather_lock:
        age = time.time() - weather_cache["at"]
        if age < (WEATHER_TTL if weather_cache["value"] else 300):
            return weather_cache["value"]
        weather_cache["at"] = time.time()
        try:
            request = Request("https://wttr.in/?format=j1", headers={"User-Agent": "curl/8"})
            with urlopen(request, timeout=8) as response:
                data = json.loads(response.read().decode("utf-8"))
            now = data["current_condition"][0]
            code = int(now["weatherCode"])
            kind = next((name for name, codes in WEATHER_KINDS.items() if code in codes), "rain")
            area = (data.get("nearest_area") or [{}])[0]
            weather_cache["value"] = {
                "temp": round(float(now["temp_C"])), "kind": kind,
                "text": now["weatherDesc"][0]["value"].strip().capitalize()[:24],
                "place": ((area.get("areaName") or [{}])[0].get("value") or "")[:40],
            }
        except Exception:  # offline, rate-limited or a changed format: the island just skips weather
            weather_cache["value"] = None
        return weather_cache["value"]


# Update check: only asks GitHub which version is newest. Nothing is downloaded or run, and the link to the
# Releases page is fixed here, never taken from GitHub's answer.
# Only the releases tagged fast-v… count: older ones on the same page belong to another app.
RELEASES_API = "https://api.github.com/repos/Sh1fuIs/urPal/releases?per_page=100"
RELEASES_PAGE = "https://github.com/Sh1fuIs/urPal/releases"
UPDATE_TTL = 6 * 60 * 60
update_cache = {"at": 0.0, "latest": None, "setup": None}
update_lock = threading.Lock()


def parse_version(text):
    match = re.fullmatch(r"v?(\d{1,4})\.(\d{1,4})\.(\d{1,4})", str(text).strip())
    return tuple(int(part) for part in match.groups()) if match else None


def app_version():
    try:
        return parse_version((agent.ROOT / "backend" / "version.txt").read_text(encoding="utf-8-sig")) or (0, 0, 0)
    except OSError:
        return (0, 0, 0)


def own_release(releases):
    """(version, release) of this app's newest release in GitHub's list; (None, None) without one."""
    start, best = "fast-", (None, None)
    for release in releases if isinstance(releases, list) else []:
        tag = str(release.get("tag_name") or "")
        version = parse_version(tag[len(start):]) if tag.startswith(start) else None
        if version and not release.get("draft") and not release.get("prerelease") and (best[0] is None or version > best[0]):
            best = version, release
    return best


def update_check(force=False):
    """{current, latest, newer, enabled}. Asks GitHub at most every 6 hours (30 minutes after a failure)."""
    current = app_version()
    info = {"current": ".".join(map(str, current)), "enabled": answer_memory.setting("updates", "on") == "on"}
    if not info["enabled"] and not force:
        return info
    with update_lock:
        age = time.time() - update_cache["at"]
        if force or age >= (UPDATE_TTL if update_cache["latest"] else 1800):
            update_cache["at"] = time.time()
            try:
                request = Request(RELEASES_API, headers={"Accept": "application/vnd.github+json",
                                                         "User-Agent": "urPal-update-check"})
                with urlopen(request, timeout=6) as response:
                    update_cache["latest"], release = own_release(json.loads(response.read(8_000_000)))
                update_cache["setup"] = setup_asset(release or {})
            except Exception:  # offline, rate-limited or an unexpected answer: just no popup this time
                update_cache["latest"] = update_cache["setup"] = None
        latest = update_cache["latest"]
    if latest:
        info["latest"] = ".".join(map(str, latest))
        info["newer"] = latest > current
    return info


SETUP_FROM = "https://github.com/Sh1fuIs/urPal/releases/download/"
SETUP_ASSET = "https://api.github.com/repos/Sh1fuIs/urPal/releases/assets/"  # the same file by its number
SETUP_MAX = 200 * 1024 * 1024
FETCH_PATIENCE, FETCH_WAIT = 60, 2  # seconds without anything new before a download gives up, and before it asks again
# A private or hand-managed copy can turn "Update now" off by placing this file next to the backend.
NO_SELF_UPDATE = Path(__file__).resolve().parent / "no-self-update.txt"


SETUP_NAME = "FastUrPal-Setup"


def setup_asset(release):
    """The release's Setup of this app, only from urPal's own GitHub releases and only with GitHub's SHA-256."""
    for asset in release.get("assets") or []:
        if not isinstance(asset, dict) or asset.get("name") != SETUP_NAME + ".exe":
            continue
        url, digest, size = asset.get("browser_download_url"), asset.get("digest"), asset.get("size")
        if (isinstance(url, str) and url.startswith(SETUP_FROM) and "/../" not in url and isinstance(digest, str)
                and re.fullmatch(r"sha256:[0-9a-f]{64}", digest) and isinstance(size, int) and 0 < size <= SETUP_MAX):
            by_number = asset.get("url")
            first = [by_number] if isinstance(by_number, str) and re.fullmatch(re.escape(SETUP_ASSET) + r"\d{1,20}", by_number) else []
            return {"urls": [*first, url], "sha256": digest[7:], "size": size}
    return None


def windows_learns(url):
    """Has Windows look at a site itself, once. It fetches an authority it doesn't have yet then, and Python, which only knows those Windows has, trusts the site from there on. Only the
    top of the site is asked for, and nothing of the answer is used."""
    parts = urlsplit(url)
    try:
        subprocess.run([str(Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "curl.exe"), "-sI", "-m", "10", "-o", "NUL", f"{parts.scheme}://{parts.netloc}/"],
                       timeout=15, creationflags=0x08000000, stdin=subprocess.DEVNULL)  # CREATE_NO_WINDOW
    except (OSError, subprocess.SubprocessError):
        pass


fetching = {"got": 0, "size": 0}  # how far the update's download is, for the page's bar


def fetch_setup(setup, target, more=None):
    """Writes the Setup to target and gives its size and SHA-256. It's asked for where the update check asks (api.github.com) and only then at github.com: another authority vouches for that
    one, and Python knows just the ones Windows has fetched for its own programs so far. On such a PC the card came up and the download failed. A broken connection goes on where it stopped. more: called with the bytes there are so far."""
    ways, digest, size, most, moved, taught = list(setup["urls"]), hashlib.sha256(), 0, 0, time.time(), set()
    with open(target, "wb") as out:
        while size < setup["size"]:
            way, why, refused = ways[0], ConnectionError("the connection ended too early"), False
            try:
                headers = {"User-Agent": "urPal-update", "Accept": "application/octet-stream", **({"Range": f"bytes={size}-"} if size else {})}
                with urlopen(Request(way, headers=headers), timeout=20) as response:
                    if size and getattr(response, "status", 200) != 206:  # the whole file again, not the rest
                        out.seek(0)
                        out.truncate()
                        digest, size = hashlib.sha256(), 0
                    while chunk := response.read(1 << 16):
                        size += len(chunk)
                        if size > setup["size"]:  # not this file
                            break
                        digest.update(chunk)
                        out.write(chunk)
                        if size > most:
                            most, moved = size, time.time()
                        if more:
                            more(size)
            except HTTPError as error:
                why, refused = error, error.code < 500
            except (OSError, HTTPException) as error:
                why, refused = error, isinstance(getattr(error, "reason", error), ssl.SSLCertVerificationError)
                if refused and len(ways) == 1 and way not in taught:  # no other address left
                    taught.add(way)
                    windows_learns(way)
                    refused = False
            if size >= setup["size"]:
                break
            ways = ways[1:] + ([] if refused else [way])  # the other address next; one that says no isn't asked again
            if not ways or time.time() - moved > FETCH_PATIENCE:
                raise why
            if not refused:
                time.sleep(FETCH_WAIT)
    return size, digest.hexdigest()


def update_now():
    """Downloads this app's newest Setup, checks it against GitHub's SHA-256, then runs it with /S. Setup closes
    urPal, updates it (key, history and settings are kept) and starts it again."""
    if NO_SELF_UPDATE.exists():
        return 409, {"message": "This copy of urPal is updated by hand. Download the new version from GitHub."}
    info = update_check(force=True)
    setup = update_cache["setup"]
    if not info.get("latest"):
        return 502, {"message": "urPal couldn't reach GitHub. Check your internet and try again."}
    if not info.get("newer"):
        return 200, {"started": False, "message": "You already have the newest urPal."}
    if not setup:
        return 502, {"message": "urPal couldn't find the new Setup on GitHub. Try again later, or download it from GitHub."}
    folder = agent.DATA / "updates"

    def clear():
        for old in folder.glob(SETUP_NAME + "-*.exe"):
            try:
                old.unlink()
            except OSError:
                pass
    target = folder / f"{SETUP_NAME}-{info['latest']}.exe"
    problem = "The download didn't finish. Check your internet and try again."
    try:
        folder.mkdir(parents=True, exist_ok=True)
        clear()
        fetching.update(got=0, size=setup["size"])
        size, digest = fetch_setup(setup, target, lambda got: fetching.update(got=got))
        if size != setup["size"] or digest != setup["sha256"]:
            problem = "The download didn't match the one on GitHub, so urPal deleted it. Try again later."
            raise ValueError(f"{size} bytes instead of {setup['size']}, or other ones")
        problem = "The new version is downloaded, but Windows or a virus scanner didn't let its Setup start."
        # Detached, so it keeps running when Setup closes urPal (and this backend) to replace its files.
        subprocess.Popen([str(target), "/S"], cwd=str(folder), close_fds=True,
                         creationflags=0x00000008 | 0x00000200)  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    except Exception as error:  # the card says what went wrong, the log says why: a start that was refused gave the card no answer at all
        agent.log_line(f"UPDATE to {info['latest']} failed: {problem} | {type(error).__name__}: {error}")
        clear()
        return 502, {"message": problem}
    agent.log_line(f"UPDATE to {info['latest']}: downloaded and checked, its Setup is started")
    return 200, {"started": True, "version": info["latest"]}


# The island's own choices (Quiet island, Move aside, where it's pinned...). They used to live only in the page's
# browser storage, which is tied to the backend's port: a new port at every start meant they were forgotten.
PREF_NAME = re.compile(r"urpal-[a-z-]{1,24}")
PREF_VALUE = re.compile(r"[a-z0-9.]{0,10}")
# Two choices saved at once (Fast urPal saves two in one click) each read, change and write the whole set: without
# this lock the second write wiped out the first.
PREFS_LOCK = threading.Lock()


def prefs():
    try:
        saved = json.loads(answer_memory.setting("island_prefs", "{}"))
    except ValueError:
        saved = {}
    return {k: v for k, v in saved.items() if isinstance(k, str) and PREF_NAME.fullmatch(k)
            and isinstance(v, str) and PREF_VALUE.fullmatch(v)} if isinstance(saved, dict) else {}


def takes_a_spoken_yes():
    """Whether a card can be answered by voice (the main window; on by itself). A risky one always needs the click."""
    return prefs().get("urpal-voice-yes") != "off"


def shares_less():
    """The switch in the main window: Gemini gets only the windows a request is about, and not what else is open."""
    return prefs().get("urpal-share-less") == "on"


def set_prefs(changes):
    """Saves {name: value}; an empty value forgets the choice."""
    if not isinstance(changes, dict) or len(changes) > 20:
        raise ValueError("Settings must be a short list.")
    for name, value in changes.items():
        if not isinstance(name, str) or not PREF_NAME.fullmatch(name) or not isinstance(value, str) or not PREF_VALUE.fullmatch(value):
            raise ValueError("That setting isn't one urPal knows.")
    with PREFS_LOCK:
        current = prefs()
        for name, value in changes.items():
            if value:
                current[name] = value
            else:
                current.pop(name, None)
        answer_memory.set_setting("island_prefs", json.dumps(current))
    return current


# Report a problem: the person sees and edits the log, then GitHub's own page opens with it filled in. Nothing is
# sent by urPal itself.
ISSUE_NEW = "https://github.com/Sh1fuIs/urPal/issues/new"
REPORT_LOG_LIMIT = 3500
LOG_HASH = re.compile(r" #[0-9a-f]{12}$")


def private_text(text):
    """Hides what identifies the person: their user folder, emails, phone-like and long numbers, keys and tokens."""
    home = str(Path.home())
    for form in {home, home.replace("\\", "/"), home.replace("\\", "\\\\")}:
        text = re.sub(re.escape(form), "%USERPROFILE%", text, flags=re.I)
    name = os.environ.get("USERNAME", "")
    if len(name) >= 3:
        text = re.sub(rf"(?i)(?<![a-z0-9]){re.escape(name)}(?![a-z0-9])", "<user>", text)
    text = re.sub(r"AIza[0-9A-Za-z_-]{20,}|\b(?:sk|ghp|gho|xox[abp])[-_][0-9A-Za-z_-]{12,}", "<key>", text)
    text = re.sub(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", "<email>", text)
    text = re.sub(r"\+?\d[\d ()-]{7,}\d", "••••", text)
    return text


def task_log(task=None):
    """The steps of one task from tasks.log (the last one, or the newest whose request starts with `task`)."""
    try:
        with open(agent.LOG, "rb") as log:
            log.seek(0, 2)
            log.seek(max(0, log.tell() - 400_000))
            lines = log.read().decode("utf-8", "replace").splitlines()
    except OSError:
        return ""
    starts = [i for i, line in enumerate(lines) if line[20:25] == "TASK "]
    if task:
        starts = [i for i in starts if lines[i][25:].startswith(str(task)[:80])] or starts
    if not starts:
        return ""
    end = next((i for i in starts if i > starts[-1]), len(lines))
    steps = [LOG_HASH.sub("", line[11:]) for line in lines[starts[-1]:end]]
    text = private_text("\n".join(steps))
    if len(text) > REPORT_LOG_LIMIT:
        text = "(earlier steps cut)\n" + text[-REPORT_LOG_LIMIT:]
    return text


def report_problem(what, log):
    from urllib.parse import urlencode
    fields = {"template": "bug.yml", "title": ("Problem: " + what.strip().splitlines()[0])[:80] if what.strip() else "",
              "expected": what.strip()[:1500], "version": "Fast urPal " + ".".join(map(str, app_version())),
              "windows": "Windows 11" if sys.getwindowsversion().build >= 22000 else "Windows 10",
              "log": log.strip()[:REPORT_LOG_LIMIT + 40]}
    webbrowser.open(ISSUE_NEW + "?" + urlencode({k: v for k, v in fields.items() if v}))
    return {"opened": True}


def glance():
    """What the closed island cycles through: weather, battery and Gemini quota."""
    return {"weather": weather(), "battery": battery(), "quota": quota()}


def tiles():
    """The library's tile layout: [{"id": ..., "hidden": bool}, ...] in the order the user arranged them."""
    try:
        saved = json.loads(answer_memory.setting("tiles", "[]"))
    except ValueError:
        return []
    return saved if isinstance(saved, list) else []


def set_tiles(value):
    if not isinstance(value, list):
        raise ValueError("Tiles must be a list.")
    clean = []
    for item in value[:40]:
        if isinstance(item, dict) and isinstance(item.get("id"), str) and re.fullmatch(r"[a-z_]{1,24}", item["id"]):
            clean.append({"id": item["id"], "hidden": item.get("hidden") is True})
    answer_memory.set_setting("tiles", json.dumps(clean))
    return clean


UNTRUSTED = set()  # the folders taken off the trusted list since urPal started


def handle(payload):
    """One library request from the page. Returns (status code, JSON-ready result)."""
    action = payload.get("action")
    text = lambda name, limit: str(payload.get(name) or "")[:limit]
    try:
        if action == "info":
            return 200, {"quota": quota(), "connections": connections()}
        if action == "set_weather":
            answer_memory.set_setting("weather", "on" if payload.get("on") is True else "off")
            return 200, {"weather": payload.get("on") is True}
        if action == "update_check":
            return 200, update_check(force=payload.get("force") is True)
        if action == "set_updates":
            answer_memory.set_setting("updates", "on" if payload.get("on") is True else "off")
            return 200, {"updates": payload.get("on") is True}
        if action == "connect_chrome":
            return 200, connect_chrome()
        if action == "open_chrome_store":
            if CHROME_STORE.startswith("https://chromewebstore.google.com/"):
                webbrowser.open(CHROME_STORE)
            return 200, {"opened": bool(CHROME_STORE)}
        if action == "open_releases":
            webbrowser.open(RELEASES_PAGE)
            return 200, {"opened": True}
        if action == "update_now":
            return update_now()
        if action == "update_progress":
            return 200, dict(fetching)
        if action in ("ear", "ear_get", "ear_stop", "set_ear"):  # urPal's own listener
            import ear_files  # here, not at the top: it imports library
            return 200, {"ear": ear_files.now, "ear_get": ear_files.get, "ear_stop": ear_files.stop}[action]() if action != "set_ear" else ear_files.choose(payload.get("on") is True)
        if action == "prefs":
            return 200, {"prefs": prefs()}
        if action == "set_prefs":
            return 200, {"prefs": set_prefs(payload.get("prefs"))}
        if action == "report_log":
            return 200, {"log": task_log(text("task", 200) or None)}
        if action == "report_problem":
            return 200, report_problem(text("what", 1500), text("log", REPORT_LOG_LIMIT + 40))
        if action == "glance":
            return 200, glance()
        if action == "tiles":
            return 200, {"tiles": tiles()}
        if action == "set_tiles":
            return 200, {"tiles": set_tiles(payload.get("tiles"))}
        if action == "quota":
            return 200, quota()
        if action == "picture":  # the drawing that goes with an answer, or null
            import drawing
            return 200, {"picture": drawing.picture(text("ask", 1500), text("reply", 3000))}
        if action == "checkup_info":
            return 200, {"on": answer_memory.setting("checkup", "on") == "on", "requests": len(agent.CANDIDATES),
                         "models": agent.models(), "wait": CHECKUP_WAIT}
        if action == "checkup":
            return 200, checkup()
        if action == "set_agents":
            count = payload.get("count")
            if count not in (1, 2):
                return 400, {"message": "Choose one or two agents."}
            import agents
            agents.set_count(count)
            return 200, {"count": count}
        if action == "set_work_style":
            style = payload.get("style")
            if style not in agent.WORK_STYLES:
                return 400, {"error": "Choose auto, hands or fast."}
            answer_memory.set_setting("work_style", style)
            return 200, {"style": style}
        if action == "set_checkup":
            answer_memory.set_setting("checkup", "on" if payload.get("on") is True else "off")
            return 200, {"on": payload.get("on") is True}
        if action == "forget_everything":
            answer_memory.clear_task_history()
            for note in answer_memory.memories():
                answer_memory.forget_memory(note["id"])
            agent.clear()
            agent.forget_log()
            return 200, {"memories": [], "tasks": []}
        if action == "tasks":  # what urPal did, for the main window (past_tasks.py)
            return 200, {"tasks": past_tasks.listed(text("query", 200), *([1] if payload.get("most") == 1 else []))}  # most: 1, the last one, for the receipt's Undo
        if action == "undo_task":
            return 200, past_tasks.take_back(payload.get("id") if type(payload.get("id")) is int else 0)
        if action == "microphones":
            import mic
            return 200, mic.choices()
        if action == "set_microphone":
            import mic
            return 200, mic.choose(text("name", 200))
        if action == "folders":  # those urPal may change files in without asking
            return 200, {"folders": folders.trusted()}
        if action == "untrust_folder":
            before = folders.trusted()
            UNTRUSTED.update(set(before) - set(folders.untrust(text("path", 1000))))
            return 200, {"folders": folders.trusted()}
        if action == "trust_folder":  # Undo, for one that was just taken off the list: any other is only trusted on a card
            if text("path", 1000) not in UNTRUSTED:
                raise ValueError("That folder wasn't trusted.")
            folders.trust(text("path", 1000))
            return 200, {"folders": folders.trusted()}
        if action == "history":
            return 200, {"tasks": answer_memory.task_history(text("query", 200), app_of=autopilot.from_action)}
        if action == "autopilot":
            return 200, autopilot.state(force=payload.get("scan") is True)
        if action == "autopilot_folder":
            folders.untrust(text("path", 1000))
            return 200, autopilot.state()
        if action == "autopilot_trust":
            return 200, autopilot.set_trust(text("id", 40), payload.get("on") is True)
        if action == "set_key":
            return 200, {"message": save_key(text("slot", 10), text("key", 200))}
        if action == "test_key":
            key = agent.read_key(KEY_FILES.get(text("slot", 10), "api_key.txt"))
            state = check_key(key) if key else "missing"
            return 200, {"state": state}
        if action == "add_contact":
            found, alias = agent.contact_app(text("app", 40)), " ".join(text("alias", 60).split())
            if not found or not alias:
                raise ValueError("Give the contact a name, an app and a number, email or username.")
            checked = agent.contact_address(found[0], text("address", 320))
            if isinstance(checked, str):
                raise ValueError(checked)
            answer_memory.remember_contact(found[0], alias, checked[0])
            return 200, {"contacts": answer_memory.contacts()}
        if action == "delete_contact":
            answer_memory.forget_contact(text("app", 20), text("alias", 60))
            return 200, {"contacts": answer_memory.contacts()}
        if action == "add_memory":
            answer_memory.add_memory(text("note", 400))
            return 200, {"memories": answer_memory.memories()}
        if isinstance(action, str) and action.startswith("remote_"):
            return 200, remote.handle(action, payload)
        if action == "delete_memory":
            if type(payload.get("id")) is not int:
                raise ValueError("Choose a note.")
            answer_memory.forget_memory(payload["id"])
            return 200, {"memories": answer_memory.memories()}
    except ValueError as error:
        return 400, {"message": str(error)}
    return 400, {"message": "Unknown request."}
