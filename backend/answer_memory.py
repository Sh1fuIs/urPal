"""Local question and answer history for the urPal planner."""
from contextlib import contextmanager, closing
import json
import os
from pathlib import Path
import re
import sqlite3
from uuid import uuid4

DATABASE = Path(os.environ["LOCALAPPDATA"]) / "Jarvis" / "answers.sqlite3"


@contextmanager
def database():
    DATABASE.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(DATABASE, timeout=10)) as db, db:
        db.row_factory = sqlite3.Row
        db.execute("""CREATE TABLE IF NOT EXISTS questions (
            id TEXT PRIMARY KEY, thread TEXT NOT NULL, task TEXT NOT NULL,
            question TEXT NOT NULL, answer TEXT, resumed INTEGER NOT NULL DEFAULT 0)""")
        db.execute("""CREATE TABLE IF NOT EXISTS draft_state (
            question_id TEXT PRIMARY KEY, details TEXT NOT NULL)""")
        db.execute("CREATE TABLE IF NOT EXISTS contacts (app TEXT, alias TEXT, address TEXT, PRIMARY KEY(app,alias))")
        db.execute("CREATE TABLE IF NOT EXISTS memories (id INTEGER PRIMARY KEY AUTOINCREMENT, note TEXT NOT NULL UNIQUE)")
        db.execute("CREATE TABLE IF NOT EXISTS action_history (id INTEGER PRIMARY KEY, request TEXT NOT NULL, result TEXT NOT NULL, details TEXT NOT NULL, created INTEGER)")
        if "created" not in {row[1] for row in db.execute("PRAGMA table_info(action_history)")}:  # a table from before it had one
            try:
                db.execute("ALTER TABLE action_history ADD COLUMN created INTEGER")
            except sqlite3.OperationalError:
                pass  # another question asked at the same moment just added it: at a first start the page asks seven at once
        db.execute("""CREATE TABLE IF NOT EXISTS gemini_usage (
            day TEXT NOT NULL, slot TEXT NOT NULL, requests INTEGER NOT NULL DEFAULT 0,
            limited TEXT NOT NULL DEFAULT '', PRIMARY KEY(day, slot))""")
        db.execute("""CREATE TABLE IF NOT EXISTS youtube_channels (
            name TEXT PRIMARY KEY, channel_id TEXT NOT NULL, checked_at INTEGER NOT NULL)""")
        db.execute("CREATE TABLE IF NOT EXISTS settings (name TEXT PRIMARY KEY, value TEXT NOT NULL)")
        # Every finished task, for the main window's list (past_tasks.py). back: what urPal can put back itself, as JSON.
        db.execute("""CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT, created INTEGER NOT NULL, request TEXT NOT NULL, answer TEXT NOT NULL,
            did TEXT NOT NULL, kind TEXT NOT NULL, back TEXT NOT NULL DEFAULT '', undone INTEGER NOT NULL DEFAULT 0)""")
        yield db


def ask(task, question, thread=None, draft=None, previous=None):
    ident = uuid4().hex
    with database() as db:
        if previous and db.execute("UPDATE questions SET resumed=1 WHERE id=? AND resumed=0", (previous,)).rowcount != 1:
            return None
        db.execute("INSERT INTO questions(id, thread, task, question) VALUES(?,?,?,?)",
                   (ident, thread or ident, task, question))
        if draft is not None:
            db.execute("INSERT INTO draft_state VALUES(?,?)", (ident, json.dumps(draft)))
    return {"kind": "clarify", "id": ident, "question": question}


def save(ident, answer):
    with database() as db:
        db.execute("UPDATE questions SET answer=? WHERE id=? AND answer IS NULL", (answer, ident))
        row = db.execute("SELECT * FROM questions WHERE id=?", (ident,)).fetchone()
        if row is None:
            raise ValueError("This question is no longer available. Submit the request again.")
        if row["answer"] != answer:
            raise ValueError("This question already has a saved answer.")
        result = dict(row)
        draft = db.execute("SELECT details FROM draft_state WHERE question_id=?", (ident,)).fetchone()
        if draft:
            result["draft"] = json.loads(draft["details"])
        return result


def claim(ident):
    with database() as db:
        return db.execute("UPDATE questions SET resumed=1 WHERE id=? AND resumed=0", (ident,)).rowcount == 1


def thread_answers(thread):
    with database() as db:
        rows = db.execute("""SELECT q.question, q.answer, d.details FROM questions q
            LEFT JOIN draft_state d ON d.question_id=q.id WHERE q.thread=? AND q.answer IS NOT NULL
            ORDER BY q.rowid""", (thread,))
        return [{"question": row["question"], "answer": row["answer"],
                 "alias": json.loads(row["details"] or "{}").get("alias", "")} for row in rows]


def relevant(task, thread=None):
    if not DATABASE.exists():
        return []
    def terms(text):
        return set(re.findall(r"\w{3,}", text.casefold())) - {
            "the", "for", "and", "can", "you", "with", "please", "open", "search", "what", "which"}
    wanted = terms(task)
    with database() as db:
        rows = db.execute("SELECT thread, task, question, answer FROM questions WHERE answer IS NOT NULL ORDER BY rowid DESC")
        ranked = []
        for row in rows:
            same_thread = row["thread"] == thread
            score = len(wanted & terms(row["task"] + " " + row["question"] + " " + row["answer"]))
            if same_thread or score:
                ranked.append(((same_thread, score), {key: row[key] for key in ("task", "question", "answer")}))
    ranked.sort(key=lambda item: item[0], reverse=True)
    return [item for _, item in ranked[:12]]
def contact(app, alias):
    if not DATABASE.exists():
        return ""
    with database() as db:
        row = db.execute("SELECT address FROM contacts WHERE app=? AND alias=?", (app, alias.casefold())).fetchone()
        return row[0] if row else ""


def remember_contact(app, alias, address):
    with database() as db:
        db.execute("INSERT OR REPLACE INTO contacts VALUES(?,?,?)", (app, alias.casefold(), address))


def memories():
    with database() as db:
        return [dict(row) for row in db.execute("SELECT id,note FROM memories ORDER BY id")]


def manage(tool, prompt):
    with database() as db:
        if tool["state"] == "remember":
            note = tool.get("note")
            if not isinstance(note, str) or not 1 <= len(note.strip()) <= 400 or note.strip() not in prompt:
                raise ValueError("urPal needs the exact fact you want remembered, up to 400 characters.")
            note = note.strip()
            db.execute("BEGIN IMMEDIATE")
            if not db.execute("SELECT 1 FROM memories WHERE note=?", (note,)).fetchone():
                if db.execute("SELECT count(*) FROM memories").fetchone()[0] >= 50:
                    raise ValueError("Memory is full. Ask urPal to forget an old note first.")
                db.execute("INSERT INTO memories(note) VALUES (?)", (note,))
            return "Saved to memory: " + note
        if tool["state"] in ("recall", "forget"):
            ident = tool.get("memory_id")
            if type(ident) is not int:
                raise ValueError("Choose a saved note.")
            row = db.execute("SELECT note FROM memories WHERE id=?", (ident,)).fetchone()
            if not row:
                return "That note is no longer in memory."
            if tool["state"] == "recall":
                return row["note"]
            db.execute("DELETE FROM memories WHERE id=?", (ident,))
            return "Removed from memory: " + row["note"]
        notes = [row[0] for row in db.execute("SELECT note FROM memories ORDER BY id")]
        return chr(10).join(notes) if notes else "You have no saved memory notes."

def record_action(request, result, details):
    with database() as db:
        db.execute("INSERT INTO action_history(request,result,details,created) VALUES (?,?,?,unixepoch())",
                   (request, result, json.dumps(details)))


def cached_channel(name):
    with database() as db:
        row = db.execute("""SELECT channel_id FROM youtube_channels WHERE name=?
            AND checked_at >= unixepoch('now', '-30 days')""", (name,)).fetchone()
        return row[0] if row else None


def cache_channel(name, channel_id):
    with database() as db:
        db.execute("INSERT OR REPLACE INTO youtube_channels VALUES (?,?,unixepoch())", (name, channel_id))


def recent_actions():
    with database() as db:
        rows = db.execute("SELECT * FROM action_history ORDER BY id DESC LIMIT 5")
        return [{**dict(row), "details": json.loads(row["details"])} for row in rows]


def older_actions(query, before_id):
    terms = list(dict.fromkeys(re.findall(r"\w+", query.lower())))[:8]
    if not terms:
        return []
    # All interpolated SQL fragments are fixed. User search terms are bound parameters.
    hit = "(instr(lower(request || ' ' || result || ' ' || details), ?) > 0)"
    score = " + ".join([hit] * len(terms))
    with database() as db:
        rows = db.execute(f"""SELECT id, request, result, details FROM (
            SELECT *, ({score}) AS score FROM action_history WHERE id < ?)
            WHERE score > 0 ORDER BY score DESC, id DESC LIMIT 5""", (*terms, before_id))
        return [{**dict(row), "details": json.loads(row["details"])} for row in rows]


def clear_task_history():
    with database() as db:
        db.execute("DELETE FROM action_history")
        db.execute("DELETE FROM tasks")
        db.execute("DELETE FROM youtube_channels")
        db.execute("DELETE FROM draft_state")
        db.execute("DELETE FROM questions")
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='skill_retries'").fetchone():
            db.execute("DELETE FROM skill_retries")

def saved_workflows():
    with database() as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='skills'").fetchone():
            return []
        return [json.loads(row[0]) for row in db.execute("SELECT definition FROM skills")]


# --- Library: contacts, memories, task history and Gemini usage, as shown in the island's library.

def contacts():
    with database() as db:
        return [dict(row) for row in db.execute("SELECT app, alias, address FROM contacts ORDER BY alias, app")]


def find_contacts(name, app=""):
    """Saved contacts matching a name, best first: exact name, then a name that contains it. One app first."""
    want = " ".join(str(name).casefold().split())
    if not want:
        return []
    with database() as db:
        rows = [dict(row) for row in db.execute("SELECT app, alias, address FROM contacts")]
    exact = [r for r in rows if r["alias"] == want]
    close = [r for r in rows if r["alias"] != want and (want in r["alias"] or r["alias"] in want.split())]
    found = exact + close
    found.sort(key=lambda r: (r["alias"] != want, bool(app) and r["app"] != app))
    return found[:10]


def has_contact(app, address):
    with database() as db:
        return db.execute("SELECT 1 FROM contacts WHERE app=? AND address=?", (app, address)).fetchone() is not None


def forget_contact(app, alias):
    with database() as db:
        db.execute("DELETE FROM contacts WHERE app=? AND alias=?", (app, alias.casefold()))


def add_memory(note):
    note = note.strip()
    if not 1 <= len(note) <= 400:
        raise ValueError("A memory note can be up to 400 characters.")
    with database() as db:
        if db.execute("SELECT count(*) FROM memories").fetchone()[0] >= 50:
            raise ValueError("Memory is full. Delete an old note first.")
        db.execute("INSERT OR IGNORE INTO memories(note) VALUES (?)", (note,))


def forget_memory(ident):
    with database() as db:
        db.execute("DELETE FROM memories WHERE id=?", (ident,))


def task_history(query="", limit=400, app_of=None):
    """Recorded actions grouped into tasks (one per request in a row), newest first. app_of(result, details) names
    the app an action was in, as (id, label, ...) or None; each task lists its apps in order, for their icons."""
    with database() as db:
        rows = [dict(row) for row in db.execute(
            "SELECT id, request, result, details, created FROM action_history ORDER BY id DESC LIMIT ?", (limit,))]
    tasks = []
    for row in rows:
        details = json.loads(row["details"] or "{}")
        failed = isinstance(details, dict) and details.get("ok") is False
        auto = isinstance(details, dict) and details.get("autopilot") is True
        found = app_of(row["result"], details) if app_of else None
        app = {"id": found[0], "label": found[1]} if found else None
        if tasks and tasks[-1]["request"] == row["request"]:
            task = tasks[-1]
            task["steps"].insert(0, row["result"])
            task["failed"] = task["failed"] or failed
            task["autopilot"] = task["autopilot"] or auto
            task["started"] = row["created"] or task["started"]
            if app:  # rows come newest first, so earlier apps go in front
                task["apps"] = [app] + [a for a in task["apps"] if a["id"] != app["id"]]
        else:
            tasks.append({"id": row["id"], "request": row["request"], "steps": [row["result"]],
                          "failed": failed, "autopilot": auto, "started": row["created"], "apps": [app] if app else []})
    want = query.casefold().strip()
    if want:
        tasks = [t for t in tasks if want in (t["request"] + " " + " ".join(t["steps"])).casefold()]
    return tasks


def keep_task(created, request, answer, did, kind, back, most):
    """One finished task, for the main window's list; the oldest go once there are more than `most`. Returns its number."""
    with database() as db:
        ident = db.execute("INSERT INTO tasks(created, request, answer, did, kind, back) VALUES (?,?,?,?,?,?)",
                           (created, request, answer, did, kind, back)).lastrowid
        db.execute("DELETE FROM tasks WHERE id <= ?", (ident - most,))
        return ident


def past_tasks(query="", most=60):
    """The newest finished tasks, those with the words of query in them."""
    words = query.casefold().split()[:8]
    fits = " AND ".join(["instr(lower(request || ' ' || answer || ' ' || did), ?) > 0"] * len(words)) or "1"
    with database() as db:
        return [dict(row) for row in db.execute(f"SELECT * FROM tasks WHERE {fits} ORDER BY id DESC LIMIT ?", (*words, most))]


def past_task(ident):
    with database() as db:
        row = db.execute("SELECT * FROM tasks WHERE id=?", (ident,)).fetchone()
        return dict(row) if row else None


def task_undone(ident):
    with database() as db:
        db.execute("UPDATE tasks SET undone=1 WHERE id=?", (ident,))


def count_request(day, slot, limited=""):
    with database() as db:
        db.execute("INSERT OR IGNORE INTO gemini_usage(day, slot) VALUES (?,?)", (day, slot))
        if limited:
            db.execute("""UPDATE gemini_usage SET limited = CASE WHEN instr(limited, ?) THEN limited
                ELSE trim(limited || ' ' || ?) END WHERE day=? AND slot=?""", (limited, limited, day, slot))
        else:
            db.execute("UPDATE gemini_usage SET requests = requests + 1 WHERE day=? AND slot=?", (day, slot))


def usage(day):
    with database() as db:
        return {row["slot"]: {"requests": row["requests"], "limited": row["limited"].split()}
                for row in db.execute("SELECT * FROM gemini_usage WHERE day=?", (day,))}


def setting(name, default=""):
    with database() as db:
        row = db.execute("SELECT value FROM settings WHERE name=?", (name,)).fetchone()
        return row["value"] if row else default


def set_setting(name, value):
    with database() as db:
        db.execute("INSERT OR REPLACE INTO settings(name, value) VALUES (?,?)", (name, value))
