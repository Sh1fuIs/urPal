"""What urPal did, for its main window: the list of finished tasks, and taking one back.

A task is taken back in one of two ways. What urPal changed itself, on the disk or in its own memory, it puts back itself, at once and without Gemini: files it wrote, changed or
deleted, a new file it saved in an app, a note, a contact. What it changed in somebody else's window (a title made bold) only that app can take back, so urPal is asked for it like for
any other task, with its cards. There's no Undo for what needed the user's yes on a card (sent, paid, deleted, run): a button can't take that back, so none is shown."""
import collections
import json
import os
import threading
import time
from pathlib import Path

import answer_memory
import file_changes

KEPT = 300  # tasks in the list
LATELY = collections.deque(maxlen=4)  # the last tasks of this run, newest last, as many as Gemini is told about (live_mode.RECENT): an older change on the screen may have others on top of it
WINDOWS = {}  # the number of a task of this run: the window it was last in, so an Undo begins there
WRITING = []  # the thread that writes the newest task down
LARGEST = 100_000_000  # bytes of a new file that is still looked at, to know later whether it's the same
FRESH = 29 * 24 * 3600  # seconds the backup of a changed file is there for sure (file_changes.prune_backups)
SPOKEN = {"(spoken)", "(what you just said)"}  # what stands for a request whose words nobody has (live_mode.VOICE_PROMPT, UNWRITTEN)

UNDO = (
    "The user pressed Undo on something you did for them before. Take back exactly that, and nothing else.\n"
    "They had asked: {request}\nYou had answered: {answer}\nWhat you did for it: {did}\n\n"
    "Look at the window as it is now first. Turn back the thing itself: bold off again, the old word in place of the new one, the box unticked, what you added taken out. The app's own "
    "undo (ctrl+z) takes back whatever came last, also what the user did since: press it only when that is what you did, look after each press, and when something else went away, bring it "
    "back at once (ctrl+y). Never close, delete or save anything that was there before your task. Is it gone already, or can't it be taken back? Then change nothing and say so, with "
    "undone: true. When it's taken back, say so in a few words with done.")


def keep(request, answer, did, back=(), made=(), changed=False, needed_yes=False, apart=False, window=None, acted=False, an_undo=False):
    """Writes one finished task down, in the background: nobody waits for it. back: what urPal can put back itself, in the order it was done. made: new files it saved in an app.
    changed: whether it changed something on the screen; needed_yes: whether the user had to say yes to any of it; apart: whether two agents did it, each in its own window; an_undo: it was to take another one back and didn't get there."""
    began = int(time.time())

    def write():
        try:
            entries = [*back, *filter(None, map(new_file, made))]
            kind = "" if an_undo else "back" if entries else "screen" if changed and not needed_yes and not apart else "" if changed or needed_yes or acted else "looked"
            ident = answer_memory.keep_task(began, str(request)[:2000], str(answer)[:4000], str(did)[:4000], kind, json.dumps(entries) if entries else "", KEPT)
            if kind == "screen" or changed:
                LATELY.append(ident)
            if window:
                WINDOWS[ident] = window
                while len(WINDOWS) > KEPT:
                    del WINDOWS[next(iter(WINDOWS))]
        except Exception as error:  # noqa: BLE001 - only the list misses it
            import agent
            agent.log_line(f"the task isn't in the list: {type(error).__name__}: {str(error)[:120]}")
    later(write)


def later(write):
    WRITING[:] = [threading.Thread(target=write, daemon=True, name="urPal keeps the task")]
    WRITING[0].start()


def new_file(path):
    """What takes back a file that wasn't there before: it goes to the Recycle Bin, as long as nobody changed it since. None for one that can't be looked at."""
    try:
        path = Path(path)
        if not path.is_file() or path.stat().st_size > LARGEST:
            return None
        return {"files": [{"ok": True, "action": "create", "path": str(path), "written": file_changes.content_hash(path)}]}
    except OSError:
        return None


def written():
    """Waits until the task that just ended is in the list."""
    for thread in list(WRITING):
        thread.join(3)


def how(row):
    """How a task can be taken back: "now", by urPal itself at once; "ask", by a request to it; "" when it can't."""
    if row["undone"]:
        return ""
    if row["kind"] == "back":
        return "now" if time.time() - row["created"] < FRESH else ""
    return "ask" if row["kind"] == "screen" and row["id"] in LATELY else ""


def listed(query="", most=60):
    written()
    return [{"id": row["id"], "request": "" if row["request"] in SPOKEN else row["request"], "answer": row["answer"], "did": row["did"], "when": row["created"], "undo": how(row),
             "undone": bool(row["undone"]), "again": row["kind"] == "looked" and row["request"] not in SPOKEN} for row in answer_memory.past_tasks(query, most)]


def names(paths):
    """"a.txt", "a.txt and b.txt", "a.txt, b.txt and 4 more"."""
    called = [os.path.basename(p) for p in paths]
    shown = called if len(called) <= 3 else [*called[:2], f"{len(called) - 2} more"]
    return " and ".join(filter(None, [", ".join(shown[:-1]), shown[-1]]))


def take_back(ident):
    """Puts back what urPal changed itself for a task. Returns {"ok", "said"}: what came of it, for the user."""
    row = answer_memory.past_task(ident)
    if not row or how(row) != "now":
        return {"ok": False, "said": "That can't be undone any more."}
    gone, restored, stayed, other = [], [], {}, 0
    for entry in reversed(json.loads(row["back"])):
        for one in file_changes.undo(entry.get("files") or []):
            if one["ok"]:
                (gone if "Recycle" in one["done"] else restored).append(one["path"])
            else:
                stayed.setdefault("it was changed since" if "changed" in one["done"] else "another file has that name now" if "there again" in one["done"]
                                  else "something has it open. Close it there and press Undo again", []).append(one["path"])
        if entry.get("note"):
            other += 1
            for note in answer_memory.memories():
                if note["note"] == entry["note"]:
                    answer_memory.forget_memory(note["id"])
        if entry.get("forgot"):
            other += 1
            answer_memory.add_memory(entry["forgot"])
        if entry.get("contact"):
            other += 1
            app, alias, before = entry["contact"]
            answer_memory.remember_contact(app, alias, before) if before else answer_memory.forget_contact(app, alias)
    said = [f"{names(gone)} {'is' if len(gone) == 1 else 'are'} in the Recycle Bin." if gone else "", f"{names(restored)} {'is' if len(restored) == 1 else 'are'} as before." if restored else "",
            *(f"{names(paths)} stayed as it is: {why}." for why, paths in stayed.items())]
    done = bool(gone or restored or other)
    if done:
        answer_memory.task_undone(ident)
    return {"ok": done, "said": " ".join(filter(None, said)) or "Undone."}


def told(ident):
    """What Gemini gets for an Undo that only the app itself can do; "" when there's nothing to take back that way."""
    row = answer_memory.past_task(ident) if ident else None
    if not row or how(row) != "ask":
        return ""
    quoted = lambda text: json.dumps(" ".join(text.split())[:600], ensure_ascii=False)  # noqa: E731
    return UNDO.format(request=quoted(row["request"]), answer=quoted(row["answer"]), did=row["did"][:1500] or "(not known: look at the window)")


def undone(ident):
    """It was taken back on the screen."""
    answer_memory.task_undone(ident)


def forget():
    LATELY.clear()
    WINDOWS.clear()
