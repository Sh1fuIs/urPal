"""The drawing that goes with an answer. When Fast urPal has answered, the page asks here whether a picture would make it clearer
than words. A short Gemini Live session of its own decides and writes its words; the island draws it (lib/jarvis/drawing.ts).
The answer is there already and no task waits for this; a new task ends it at once, since a key allows only a few sessions."""
import json
import re
import threading
import time
from pathlib import Path

import agent

WAIT = 9  # seconds: a drawing that comes later has nothing to do with what's on the screen any more
REST = 60  # after Gemini refused a session
SHORTEST = 40  # letters of an answer: "I've opened Spotify for you." has nothing to draw
SEEN_MOST = 1500  # letters of the page that go along
AROUND = 10  # lines round each one the answer is about: "take the Nova 5" needs the other phones too
BOX = Path(__file__).with_name("drawings.txt")  # the names of the ready drawings: the same as in lib/jarvis/quickdraw.json
SAME = {"home": "house", "fire": "campfire", "phone": "cell phone", "plane": "airplane", "bike": "bicycle", "money": "banknote", "water": "water drop",
        "globe": "earth", "wave": "sea", "waves": "sea", "ocean": "sea", "coin": "coin", "man": "person", "woman": "person", "people": "person"}
KINDS = ("steps", "cycle", "compare", "amounts", "change", "parts", "tree", "timeline", "overlap", "scene")
FITS = ("it", "part")

ASK = (
    "You sit beside urPal, an assistant on the user's PC. You get what the user asked, what urPal answered and, if it looked something up, what the "
    "pages said. Answer every time with one call of picture and nothing else. Decide whether a picture on their screen would make the answer clearer "
    "than the words alone. It does whenever a person explaining this would reach for a pen: it has an order, a place, parts, amounts, a difference or a "
    "shape. They won't ask for it, so don't wait for that. kind none when it's one plain fact or number, a chat, feelings, a joke, a thank you, a "
    "question back, says that something couldn't be done or found, or only says that something was done. Take facts only from the answer, the pages and "
    "what is generally known; never make up a number or a name, and leave out what you know nothing of (no \"other phone\"). Words in the user's language, at most 4 per item, 2 to 7 items. When the user chooses between "
    "things and the pages say how each one is, compare them with those facts. With a number for each thing, take amounts or change and give the numbers. There is a box of small ready drawings. For each item give in drawing the one that shows this very "
    "thing, so that a person sees at once what it is, and say in fits how well it does: a wrong drawing is worse than none, and a company, a shop or an "
    "app has none. kind scene: when things act "
    "on each other in a place, put the drawings on a sheet 100 wide and 56 high where they belong, like a person sketching it: x and y are the middle, "
    "size 8 to 30, nothing on top of each other, and to names the items an arrow goes to. The drawings: ")

TEXT = {"type": "STRING"}
PICTURE = {"type": "OBJECT", "properties": {
    "kind": {"type": "STRING", "enum": ["none", *KINDS], "description":
             "steps: do this, then that; how something goes from start to end. cycle: goes round and begins again. compare: two to four things side by "
             "side. amounts: how much or how many of each. change: one thing going up or down over time. parts: what something is made of. tree: what "
             "belongs under what. timeline: what happened when. overlap: what two things share and what only one has. scene: things in a place that act "
             "on each other, sketched from the ready drawings. none: no picture."},
    "title": TEXT,
    "rows": {"type": "ARRAY", "items": TEXT, "description": "compare only: what is compared, such as Price, Speed."},
    "items": {"type": "ARRAY", "items": {"type": "OBJECT", "properties": {
        "words": TEXT,
        "more": {"type": "STRING", "description": "A few words under it, or the year or date for timeline."},
        "number": {"type": "NUMBER", "description": "amounts, change: how much."},
        "unit": TEXT,
        "under": {"type": "STRING", "description": "tree: the words of the item it belongs under. overlap, always: the name of the one of the two it "
                                                   "belongs to, or both."},
        "cells": {"type": "ARRAY", "items": TEXT, "description": "compare: its answer for each of rows."},
        "best": {"type": "BOOLEAN"},
        "drawing": {"type": "STRING", "description": "The name of one ready drawing."},
        "fits": {"type": "STRING", "enum": [*FITS, "no"], "description":
                 "it: the drawing is this very thing. part: an example of it, a part of it, what it is done with, or everybody's sign for it (a carrot for "
                 "vegetables, scissors for a haircut, a suitcase for a trip). no: it only looks a bit like it, or a person who sees it would think of "
                 "something else (a ball for a cell, a hat for a roof, a belt for a rope)."},
        "x": {"type": "NUMBER", "description": "scene only"}, "y": {"type": "NUMBER", "description": "scene only"},
        "size": {"type": "NUMBER", "description": "scene only"},
        "to": {"type": "ARRAY", "items": TEXT, "description": "scene: the words of the items an arrow goes to."}}, "required": ["words"]}}},
    "required": ["kind"]}

LOCK = threading.Lock()
now = {"turn": 0, "live": None, "rest": 0.0, "seen": ""}


def names():
    """The ready drawings, by name."""
    try:
        return [line for line in BOX.read_text("utf-8").splitlines() if line]
    except OSError:
        return []


def noted(text):
    """What was on the pages of the task that has just been answered; "" when it looked at none."""
    now["seen"] = str(text or "")


def about(reply, seen):
    """The lines of the pages that this answer is about: those with its numbers, its names or two of its longer words, and the ones around them.
    The page that only happened to be open while somebody asked why it rains isn't."""
    lines, reply = [" ".join(line.split()) for line in str(seen or "").splitlines() if line.strip()], str(reply)
    sure = {m.casefold() for m in re.findall(r"\d[\d.,]*\d|(?<=[^\s.!?:] )[^\W\d_a-z][^\W\d_]{2,}", reply)}  # a number, or a name inside a sentence
    marks = {m.casefold() for m in re.findall(r"[^\W\d_]{5,}", reply)}
    hits = [n for n, line in enumerate(lines) if (words := line.casefold()) and (any(m in words for m in sure) or sum(m in words for m in marks) >= 2)]
    near = sorted({n for hit in hits for n in range(hit - AROUND, hit + AROUND + 1) if 0 <= n < len(lines)})
    return "\n".join(lines[n][:240] for n in near)[:SEEN_MOST]


def stop():
    """Another session is needed, or another answer is up: no drawing for the one before, and its session is over."""
    with LOCK:
        now["turn"] += 1
        live, now["live"] = now["live"], None
    if live:
        live.close()


def number(value):
    try:
        value = float(value)
        return value if abs(value) < 1e15 else None
    except (TypeError, ValueError):
        return None


def short(value, most=60):
    return " ".join(str(value or "").replace("\\'", "'").split())[:most]


def clean(picture, box=None):
    """Only what the page can draw, or None: Gemini's answer checked, and a drawing that doesn't really fit left out."""
    kind = re.match(r"[a-z]*", str(picture.get("kind")))[0] if isinstance(picture, dict) else ""  # real: "scene, to send it by radio waves"
    if kind not in KINDS or not isinstance(picture.get("items"), list):
        return None
    box, items = set(names() if box is None else box), []
    for given in picture["items"][:8]:
        if not isinstance(given, dict) or not short(given.get("words")):
            continue
        item = {"words": short(given["words"]), **{k: short(given.get(k)) for k in ("more", "unit", "under") if short(given.get(k))}}
        item.update({k: v for k in ("number", "x", "y", "size") if (v := number(given.get(k))) is not None})
        if isinstance(given.get("cells"), list):
            item["cells"] = [short(cell) for cell in given["cells"][:6]]
        if isinstance(given.get("to"), list):
            item["to"] = [short(name) for name in given["to"][:6]]
        if given.get("best") is True:
            item["best"] = True
        drawing = short(given.get("drawing")).casefold()
        drawing = SAME.get(drawing, drawing)
        if drawing in box and given.get("fits") in FITS:
            item["drawing"] = drawing
        items.append(item)
    if len(items) < 2 or kind == "change" and sum("number" in item for item in items) < 2 or kind == "scene" and not any("drawing" in i for i in items):
        return None
    if kind == "overlap" and len({i.get("under", "").casefold() for i in items} - {"", "both"}) != 2:
        kind = "parts"
        for item in items:
            item.pop("under", None)
    drawn = [item.get("drawing") for item in items]
    if len(set(drawn)) == 1 and (len(items) > 2 or kind == "compare"):  # the same bow tie five times for the five steps of a knot says nothing
        for item in items:
            item.pop("drawing", None)
    return {"kind": kind, "title": short(picture.get("title"), 80), "items": items,
            **({"rows": [short(row) for row in picture["rows"][:6]]} if isinstance(picture.get("rows"), list) and kind == "compare" else {})}


def decide(live, ask, reply, seen):
    """One question to a session that has just been opened: Gemini's own answer, unchecked."""
    until = time.time() + WAIT
    live.send({"setup": {"model": f"models/{model()}", "generationConfig": {"responseModalities": ["AUDIO"], "thinkingConfig": {"thinkingLevel": "low"}},
                         "systemInstruction": {"parts": [{"text": ASK + ", ".join(names()) + "."}]},
                         "tools": [{"functionDeclarations": [{"name": "picture", "description": "The picture that goes with urPal's answer, or kind none.",
                                                              "parameters": PICTURE}]}]}})
    while time.time() < until:
        live.s.settimeout(max(0.1, until - time.time()))
        raw = live.recv()
        if raw is None:
            raise ConnectionError(live.closed or "closed")
        message = json.loads(raw)
        if "setupComplete" in message:
            live.send({"realtimeInput": {"text": f"The user asked: {ask[:1500]}\nurPal answered: {reply[:3000]}" + (f"\nWhat it saw: {seen}" if seen else "")}})
        for call in (message.get("toolCall") or {}).get("functionCalls") or []:
            return call.get("args")
        if (message.get("serverContent") or {}).get("turnComplete"):
            break
    return None


def model():
    import live_mode
    return live_mode.THINK_MODEL


def connect(key):
    import live_mode  # here, not at the top: live_mode imports this
    return live_mode.Socket(key, aside=True)


def picture(ask, reply):
    """The picture for this answer, or None. Never raises: an answer without a drawing is still an answer."""
    ask, reply, began = str(ask or "").strip(), str(reply or "").strip(), time.time()
    key = agent.read_key("api_key.txt")
    if len(reply) < SHORTEST or not key or began < now["rest"]:
        return None
    stop()
    turn, live = now["turn"], None
    try:
        live = connect(key)
        with LOCK:
            if turn != now["turn"]:  # a new task while it connected
                return None
            now["live"] = live
        got = clean(decide(live, ask, reply, about(reply, now["seen"])))
        if turn != now["turn"]:
            return None
        drawn = [i["drawing"] for i in got["items"] if "drawing" in i] if got else []
        agent.log_line(f"DRAWING {got['kind'] if got else 'none'} after {time.time() - began:.1f}s" + (f" | {', '.join(drawn)}" if drawn else ""))
        return got
    except Exception as error:  # noqa: BLE001 - no drawing, that's all
        if turn == now["turn"]:
            now["rest"] = time.time() + REST
            agent.log_line(f"DRAWING none: {type(error).__name__}: {str(error)[:100]}")
        return None
    finally:
        if live:
            live.close()
        with LOCK:
            if now["live"] is live:
                now["live"] = None
