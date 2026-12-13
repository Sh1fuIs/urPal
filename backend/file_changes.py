"""Create, edit and delete files after the user approves the exact changes on a sheet in the island.

plan() checks every change and reads what the user needs to see (the file now, the file after).
apply() then does exactly those changes and nothing else: a file that changed since the user looked is
skipped. Edited and deleted files are backed up first (deleted ones also go to the Recycle Bin), so undo() can put
everything back: it only touches a file that is still exactly as urPal left it.
"""
import ctypes
import datetime
import hashlib
import os
import re
import shutil
import time
from ctypes import wintypes
from pathlib import Path

import documents

HOME = Path.home()
DATA = Path(os.environ.get("LOCALAPPDATA", HOME)) / "Jarvis"
BACKUPS = DATA / "backups"
BACKUP_DAYS = 30
MAX_CHANGES = 20
MAX_TEXT_BYTES = 1_000_000        # edits only touch text files up to this size
PREVIEW_CHARS = 100_000            # per file shown on the sheet
PREVIEW_BUDGET = 400_000           # for the whole sheet
PRIVATE = re.compile(r"(?i)api[_ -]?key|gemini_key|password|\.env\b")
PROGRAMS = (".exe", ".dll", ".sys", ".bat", ".cmd", ".ps1", ".psm1", ".vbs", ".js", ".jse", ".wsf", ".lnk",
            ".msi", ".scr", ".reg", ".com", ".hta", ".cpl")


class Refused(Exception):
    """A change urPal won't make; the message says why, for Gemini and the user."""


def resolve(raw, app_root):
    text = os.path.expandvars(os.path.expanduser(str(raw).strip().strip('"')))
    if not text:
        raise Refused("A path is empty.")
    path = Path(text)
    if not path.is_absolute():
        path = HOME / path
    path = path.resolve()          # follows links, so the checks below apply to the real file
    blocked = [Path(os.environ.get("SystemRoot", r"C:\Windows")), Path(os.environ.get("ProgramFiles", r"C:\Program Files")),
               Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")),
               Path(os.environ.get("ProgramData", r"C:\ProgramData")), HOME / "AppData", DATA, Path(app_root)]
    for folder in blocked:
        if path == folder.resolve() or folder.resolve() in path.parents:
            raise Refused(f"{path} is in a system or app folder. urPal only changes your own files.")
    system_drive = Path(os.environ.get("SystemDrive", "C:") + "\\").resolve()
    if path.anchor.casefold() == str(system_drive).casefold() and HOME.resolve() not in path.parents:
        raise Refused(f"{path} is outside your user folder. urPal only changes your own files.")
    if PRIVATE.search(path.name):
        raise Refused(f"{path.name} looks like a key or password file, so urPal won't touch it.")
    return path


def place(folder):
    """A short folder name for the sheet: "Desktop / Notes" inside the home folder, else the full path."""
    try:
        parts = folder.relative_to(HOME.resolve()).parts
    except ValueError:
        return str(folder)
    return " / ".join(parts) or "Home folder"


def content_hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def undo(results):
    """Put back what apply() changed, newest first. A file that was changed again since (by the user or another
    program) is left alone, so undo never throws away newer work. Returns one line per change."""
    report = []
    for result in reversed([r for r in results if r.get("ok")]):
        path, action = Path(result["path"]), result["action"]
        try:
            if action == "delete":
                if path.exists():
                    raise OSError("a file with that name is there again")
                path.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(result["backup"], path)
                report.append({"path": str(path), "ok": True, "done": "Restored"})
                continue
            if not path.is_file() or content_hash(path) != result.get("written"):
                raise OSError("it changed after urPal's change")
            if action == "create":
                recycle(path)
                report.append({"path": str(path), "ok": True, "done": "Removed (in the Recycle Bin)"})
            else:
                shutil.copy2(result["backup"], path)
                report.append({"path": str(path), "ok": True, "done": "Put back as it was"})
        except (OSError, KeyError) as error:
            report.append({"path": str(path), "ok": False, "done": f"Left alone: {error}"})
    return report


def fingerprint(path):
    stat = path.stat()
    return stat.st_mtime_ns, stat.st_size, hashlib.sha256(path.read_bytes()).hexdigest()


def read_text(path):
    """(text, bom, newline) of a UTF-8 text file, or None when it isn't one."""
    data = path.read_bytes()
    if len(data) > MAX_TEXT_BYTES or b"\x00" in data[:8192]:
        return None
    bom = data.startswith(b"\xef\xbb\xbf")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return None
    return text, bom, "\r\n" if "\r\n" in text else "\n"


def plan(changes, app_root):
    """Check the proposed changes. Returns the list the sheet shows (with previews) and apply() uses."""
    if not isinstance(changes, list) or not changes:
        raise Refused("No file changes were given.")
    if len(changes) > MAX_CHANGES:
        raise Refused(f"At most {MAX_CHANGES} files at a time.")
    planned, seen, budget = [], set(), PREVIEW_BUDGET
    for index, change in enumerate(changes):
        action = str(change.get("action", "")).casefold().strip()
        if action not in ("create", "edit", "delete"):
            raise Refused(f"Unknown action {action!r}: use create, edit or delete.")
        path = resolve(change.get("path", ""), app_root)
        if str(path).casefold() in seen:
            raise Refused(f"{path.name} appears twice.")
        seen.add(str(path).casefold())
        item = {"id": index, "action": action, "path": str(path), "name": path.name, "folder": str(path.parent),
                "place": place(path.parent)}
        if action in ("create", "edit"):
            if path.suffix.casefold() in PROGRAMS:
                raise Refused(f"{path.name} is a program or script file. urPal only writes documents and text.")
            content = str(change.get("content", ""))
            if len(content.encode("utf-8")) > MAX_TEXT_BYTES:
                raise Refused(f"The new {path.name} is too big (over 1 MB).")
        if action == "create":
            try:
                documents.check(path.name)
            except documents.Unsupported as unsupported:
                raise Refused(str(unsupported))
            if path.exists():
                raise Refused(f"{path} already exists. Use edit to change it.")
            item.update(new=content, size=len(content.encode("utf-8")))
        else:
            if not path.is_file():
                raise Refused(f"{path} isn't an existing file." + (" Folders can't be changed here." if path.is_dir() else ""))
            item["fingerprint"] = fingerprint(path)
            item["size"] = item["fingerprint"][1]
            current = read_text(path)
            if action == "edit":
                if current is None:
                    raise Refused(f"{path.name} isn't a plain text file, so urPal can't edit it.")
                old, bom, newline = current
                new = content.replace("\r\n", "\n")
                if newline == "\r\n":
                    new = new.replace("\n", "\r\n")
                if new == old:
                    raise Refused(f"The new {path.name} is the same as the old one.")
                item.update(old=old, new=new, bom=bom)
            elif current is not None:
                item["old"] = current[0]
        # What the sheet shows: whole texts while they fit, otherwise the start of them.
        for key in ("old", "new"):
            if key in item:
                text = item[key]
                shown = text[:min(PREVIEW_CHARS, max(budget, 0))]
                budget -= len(shown)
                item[key + "_preview"] = shown
                item[key + "_cut"] = len(shown) < len(text)
        planned.append(item)
    return planned


def for_sheet(planned):
    """The planned changes without the full texts or fingerprints, for the approval event."""
    keep = ("id", "action", "path", "name", "folder", "place", "size")
    sheet = []
    for item in planned:
        entry = {key: item[key] for key in keep}
        for key in ("old", "new"):
            if key + "_preview" in item:
                entry[key] = item[key + "_preview"]
                entry[key + "_cut"] = item[key + "_cut"]
        sheet.append(entry)
    return sheet


def summary(planned):
    verbs = {"create": "Create", "edit": "Edit", "delete": "Delete (to Recycle Bin)"}
    return "\n".join(f"{verbs[item['action']]}: {item['path']}" for item in planned)


class SHFILEOPSTRUCTW(ctypes.Structure):
    _fields_ = [("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT), ("pFrom", wintypes.LPCWSTR),
                ("pTo", wintypes.LPCWSTR), ("fFlags", ctypes.c_ushort), ("fAnyOperationsAborted", wintypes.BOOL),
                ("hNameMappings", ctypes.c_void_p), ("lpszProgressTitle", wintypes.LPCWSTR)]


def recycle(path):
    """Move a file to the Recycle Bin (not a permanent delete)."""
    operation = SHFILEOPSTRUCTW(wFunc=3, pFrom=str(path) + "\0\0",           # FO_DELETE
                                fFlags=0x0040 | 0x0010 | 0x0004 | 0x0400)  # ALLOWUNDO, NOCONFIRMATION, SILENT, NOERRORUI
    result = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(operation))
    if result or operation.fAnyOperationsAborted or path.exists():
        raise OSError(f"Windows couldn't move it to the Recycle Bin (code {result}).")


def prune_backups():
    cutoff = time.time() - BACKUP_DAYS * 86400
    if BACKUPS.is_dir():
        for folder in BACKUPS.iterdir():
            try:
                if folder.is_dir() and folder.stat().st_mtime < cutoff:
                    shutil.rmtree(folder)
            except OSError:
                pass


def apply(planned):
    """Make the approved changes. Returns one result per change; a change that can't be made is skipped."""
    prune_backups()
    backup_dir = BACKUPS / datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    results = []
    for item in planned:
        path = Path(item["path"])
        result = {"action": item["action"], "path": item["path"]}
        try:
            if item["action"] == "create":
                if path.exists():
                    raise OSError("A file with that name appeared since you approved, so it was left alone.")
                path.parent.mkdir(parents=True, exist_ok=True)
                documents.write(path, item["new"])
                result["written"] = content_hash(path)
            else:
                if not path.is_file() or fingerprint(path) != item["fingerprint"]:
                    raise OSError("The file changed since you approved, so it was left alone.")
                if item["action"] == "edit":
                    backup_dir.mkdir(parents=True, exist_ok=True)
                    backup = backup_dir / f"{item['id']}-{path.name}"
                    shutil.copy2(path, backup)
                    data = item["new"].encode("utf-8")
                    path.write_bytes((b"\xef\xbb\xbf" if item["bom"] else b"") + data)
                    result["backup"] = str(backup)
                    result["written"] = content_hash(path)
                else:
                    backup_dir.mkdir(parents=True, exist_ok=True)
                    backup = backup_dir / f"{item['id']}-{path.name}"
                    shutil.copy2(path, backup)
                    result["backup"] = str(backup)
                    recycle(path)
                    result["recycle_bin"] = True
            result["ok"] = True
        except OSError as error:
            result.update(ok=False, error=str(error))
        results.append(result)
    return results
