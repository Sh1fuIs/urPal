"""Persist previously proposed Jarvis workflows when their approval arrives."""
import hashlib
import json

import answer_memory

NAMES = {"site": "Open a site", "web_results": "Search the web", "youtube_results": "Search YouTube",
         "video_result": "Find a video", "playback": "Play a video", "message": "Prepare a message",
         "factual_answer": "Research a question"}


def definition(name, outcomes):
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 80 or not name.isprintable():
        raise ValueError("Gemini returned an invalid tool name.")
    if not isinstance(outcomes, list) or not 1 <= len(outcomes) <= 16 or not all(
            isinstance(item, str) and item in NAMES for item in outcomes):
        raise ValueError("The proposed tool contains an unsupported operation.")
    return {"name": name.strip(), "outcomes": outcomes}


def tables(db):
    db.execute("CREATE TABLE IF NOT EXISTS skills (id TEXT PRIMARY KEY, definition TEXT NOT NULL)")
    db.execute("CREATE TABLE IF NOT EXISTS skill_retries (request TEXT PRIMARY KEY, skill TEXT NOT NULL)")


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def install(prompt, continuation):
    if continuation["answer"] != "Create tool":
        raise ValueError("Use the Create tool button to save this workflow.")
    spec = definition(**continuation["draft"]["tool"])
    encoded = json.dumps(spec, sort_keys=True)
    ident = digest(encoded)
    with answer_memory.database() as db:
        tables(db)
        if db.execute("UPDATE questions SET resumed=1 WHERE id=? AND resumed=0", (continuation["id"],)).rowcount:
            db.execute("INSERT OR IGNORE INTO skills VALUES (?,?)", (ident, encoded))
            db.execute("INSERT OR REPLACE INTO skill_retries VALUES (?,?)", (digest(prompt.strip()), ident))
    return spec["name"]
