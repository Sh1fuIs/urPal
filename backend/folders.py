"""Trusted folders: folders the user said urPal may work in without asking, like a project folder.

A PowerShell command or Python script that only works inside a trusted folder runs without a Run card. It must
name the folder (or files in it), name nothing outside it, and do nothing risky: commands that delete, download,
install or change settings still ask every time (agent.risky), wherever they work.

Only the user's own folders can be trusted: never their whole user folder, a drive, Windows, Program Files,
AppData, urPal's own folders, or a folder of keys and sign-in details.
"""
import json
import os
import re
from pathlib import Path

import answer_memory
import file_changes

ROOT = Path(__file__).resolve().parents[1]  # urPal itself: never trusted
SETTING = "trusted_folders"
LIMIT = 30
SECRET = re.compile(r"(?i)(^|[\\/])\.(ssh|aws|azure|gnupg|kube|docker)([\\/]|$)|credentials|login data|cookies")

# Places a command can name that aren't a plain folder: other drives' shares, the registry, certificates, etc.
NOT_FILES = re.compile(r"(?i)\\\\[^\\\s]|(?<!\$)\b(hk(lm|cu|cr|u|cc)|registry|cert|env|variable|function|alias|wsman):")
# A path written out in a command: C:\..., C:/..., or one starting at the user's folder.
HOME_START = r"(?:\$env:userprofile|\$home|%userprofile%|~)"
START = r"(?:[a-z]:|" + HOME_START + r")"
PATH = re.compile(r"(?ix)"
                  r'"(' + START + r'(?:[\\/][^"]*)?)"'
                  r"|'(" + START + r"(?:[\\/][^']*)?)'"
                  r"|(?<![\w$%~])(" + START + r"[\\/][^\s\"'|;&<>(),`]*)")


def _expand(raw):
    text = re.sub(r"(?i)^(\$env:userprofile|\$home|%userprofile%|~)", lambda _: str(file_changes.HOME), raw.strip())
    return text.replace("/", "\\").rstrip("\\") or text


def _norm(path):
    return str(path).rstrip("\\").casefold()


def inside(path, folder):
    """path is folder itself or somewhere in it."""
    p, f = _norm(path), _norm(folder)
    return p == f or p.startswith(f + "\\")


def safe_folder(raw):
    """The folder as a resolved path if the user may trust it, else None."""
    try:
        path = file_changes.resolve(str(raw), ROOT)
    except file_changes.Refused:
        return None
    home = file_changes.HOME.resolve()
    if path == home or path in home.parents or len(path.parts) < 3 or SECRET.search(str(path)):
        return None  # the whole user folder, a drive, or something above them, or a folder of keys
    if path.exists() and not path.is_dir():
        return None
    return path


def trusted():
    try:
        found = json.loads(answer_memory.setting(SETTING, "[]"))
    except ValueError:
        return []
    return [f for f in found if isinstance(f, str)]


def trust(raw):
    folder = safe_folder(raw)
    if folder is None:
        raise ValueError("urPal can't trust that folder: only your own folders, not your whole user folder, a drive "
                         "or a system or app folder.")
    folders = [f for f in trusted() if _norm(f) != _norm(folder)]
    folders.append(str(folder))
    answer_memory.set_setting(SETTING, json.dumps(folders[-LIMIT:]))
    return str(folder)


def untrust(raw):
    folders = [f for f in trusted() if _norm(f) != _norm(str(raw))]
    answer_memory.set_setting(SETTING, json.dumps(folders))
    return folders


def paths_in(code):
    """Every file or folder path a command or script names, expanded, or None if it names something that isn't
    a plain path (a share, the registry, ..) or climbs out with "..": such a command always asks."""
    code = str(code or "")
    if NOT_FILES.search(code) or re.search(r"(^|[\\/\s\"'])\.\.([\\/\s\"']|$)", code):
        return None
    found = []
    for match in PATH.finditer(code):
        raw = next(group for group in match.groups() if group)
        if any(ch in raw for ch in "$%*?") and not re.match(r"(?i)^(\$env:userprofile|\$home|%userprofile%)", raw):
            # a variable or wildcard inside the path: the folder part before it still counts
            raw = re.split(r"[$%*?]", raw, 1)[0]
        found.append(_expand(raw))
    return found


def covering(code):
    """The trusted folder a command works in, if it names only paths inside one trusted folder (at least one)."""
    paths = paths_in(code)
    if not paths:
        return None
    for folder in trusted():
        if all(inside(p, folder) for p in paths):
            return folder
    return None


def offer(code):
    """The folder a Run card can offer to trust: the one folder every path in the command is in (a file's folder
    for a file), if the user may trust it. None if the paths are spread out or there are none."""
    paths = paths_in(code)
    if not paths:
        return None
    folders = []
    for raw in paths:
        path = Path(raw)
        folders.append(path.parent if path.suffix and not path.is_dir() else path)
    common = os.path.commonpath([str(f) for f in folders]) if len({f.drive.casefold() for f in folders}) == 1 else None
    if not common:
        return None
    folder = safe_folder(common)
    return str(folder) if folder else None
