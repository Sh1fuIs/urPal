import json
import os
import socket
import re
import random
import sys
import time

import webbrowser
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parent))
import planner
import agent
import library
import skills
import messaging
import discord_dm
import whatsapp_draft
import answer_memory
import sqlite3

ROOT = Path(__file__).resolve().parents[1]
SITES = {"youtube": "https://www.youtube.com/", "whatsapp": "https://web.whatsapp.com/",
         "discord": "https://discord.com/app", "google": "https://www.google.com/", "gmail": "https://mail.google.com/"}
# Only local, known Windows settings pages can be launched from the help popup.
SETTINGS = {
    "camera": ("camera permissions", "ms-settings:privacy-webcam"),
    "microphone": ("microphone permissions", "ms-settings:privacy-microphone"),
    "location": ("location permissions", "ms-settings:privacy-location"),
    "notifications": ("notification settings", "ms-settings:notifications"),
    "contacts": ("contacts permissions", "ms-settings:privacy-contacts"),
    "calendar": ("calendar permissions", "ms-settings:privacy-calendar"),
    "pictures": ("pictures permissions", "ms-settings:privacy-pictures"),
    "filesystem": ("file system permissions", "ms-settings:privacy-broadfilesystemaccess"),
}

def gemini(instruction, context, emit):
    key = agent.read_key("api_key.txt")
    if not key:
        raise ValueError(agent.NO_KEY)
    backup = agent.read_key("api_key_backup.txt")
    body = {"systemInstruction": {"parts": [{"text": instruction}]},
            "contents": [{"parts": [{"text": json.dumps(context, ensure_ascii=False)}]}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0.1,
                                 "responseJsonSchema": (planner.direct_schema(context) if instruction == planner.DIRECT
                                                        else planner.response_schema(instruction == planner.COLLECT, context))}}
    models = [os.environ["JARVIS_MODEL"]] if os.environ.get("JARVIS_MODEL") else [
        "gemini-3.1-flash-lite", "gemini-flash-lite-latest"]
    data = None
    for index, model in enumerate(models):
        request = Request(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                          data=json.dumps(body).encode(), headers={"Content-Type": "application/json", "x-goog-api-key": key})
        using_backup = False
        for attempt in range(3):
            try:
                with urlopen(request, timeout=45) as response:
                    data = json.load(response)
                break
            except HTTPError as error:
                if error.code in (502, 503, 504) and backup and backup != key and not using_backup:
                    delay = random.uniform(1, 2)
                    using_backup = True
                    request.add_header("x-goog-api-key", backup)
                    emit("status", label=f"{model} returned HTTP {error.code} · Retrying with the backup key")
                    time.sleep(delay)
                    continue
                if error.code == 429:
                    try:
                        detail = json.loads(error.read(16384)).get("error", {}).get("details", [])
                    except (ValueError, AttributeError):
                        detail = []
                    quotas = [v.get("quotaId", "") for d in detail for v in d.get("violations", [])]
                    daily = any("perday" in q.lower() for q in quotas)
                    wait = next((d.get("retryDelay", "") for d in detail if d.get("retryDelay")), "")
                    seconds = float(wait[:-1]) if isinstance(wait, str) and re.fullmatch(r"\d+(?:\.\d+)?s", wait) else 0
                    if not daily and attempt == 0 and 0 < seconds <= 60:
                        emit("status", label=f"Google rate limit · Retrying in {int(seconds) + 1} seconds")
                        time.sleep(seconds + 0.2)
                        continue
                    if daily:
                        raise ValueError("The daily Gemini API quota is exhausted. Jarvis paused this request.") from None
                    raise
                if error.code in (502, 503, 504) and index == len(models) - 1 and attempt == int(using_backup):
                    retry = error.headers.get("Retry-After", "3")
                    seconds = int(retry) if retry.isdigit() else 3
                    if seconds <= 30:
                        emit("status", label=f"Google is temporarily unavailable · Retrying in {seconds} seconds")
                        time.sleep(seconds)
                        continue
                if error.code not in (503, 502, 504, 404) or index + 1 == len(models):
                    raise
                emit("status", label=f"Gemini returned HTTP {error.code}. Trying {models[index + 1]}.")
                break
            except (TimeoutError, URLError) as error:
                if isinstance(error, URLError) and not isinstance(error.reason, TimeoutError):
                    raise
                if backup and backup != key and not using_backup:
                    using_backup = True
                    request.add_header("x-goog-api-key", backup)
                    emit("status", label=f"{model} timed out · Trying the backup key")
                    continue
                if index + 1 == len(models):
                    raise TimeoutError(f"{model} did not respond in time.") from None
                emit("status", label=f"{model} timed out · Trying {models[index + 1]}")
                break
        if data is not None:
            break
    parts = data["candidates"][0]["content"]["parts"]
    reply = json.loads("".join(p.get("text", "") for p in parts if not p.get("thought")))
    if instruction in (planner.DIRECT, planner.PLAN) and isinstance(reply, dict) and reply.get("state") in ("execute", "lookup"):
        steps = reply.get("steps")
        if isinstance(steps, list):
            normalized = []
            for step in steps:
                if not isinstance(step, dict):
                    normalized.append(None)
                    continue
                action = step.get("action")
                arg = step.get("value")
                if action in ("open_channel", "show_result", "play_video"):
                    arg = step.get("fact_id") or arg
                elif action in ("answer", "message"):
                    arg = step.get("details")
                normalized.append([action, arg])
            reply["steps"] = normalized
    return reply


def destination(step):
    if isinstance(step, list) and len(step) == 2 and step[0] == "whatsapp_draft" and isinstance(step[1], dict):
        return whatsapp_draft.url(step[1])
    if not isinstance(step, list) or len(step) != 2 or not all(isinstance(x, str) for x in step):
        return None
    action, value = step
    if action == "open" and value in SITES:
        return value.title(), SITES[value]
    if value.strip() and len(value) <= 512:
        if action == "youtube_search":
            return "YouTube search", SITES["youtube"] + "results?" + urlencode({"search_query": value})
        if action == "web_search":
            return "Google search", SITES["google"] + "search?" + urlencode({"q": value})


def execute(prompt, emit, continuation=None):
    previous = continuation.get("draft", {}) if continuation else {}
    if previous.get("stage") == "dispatch":
        if continuation["answer"] != "Send":
            raise ValueError("Use the Send Discord message button for this step.")
        if not discord_dm.TOKEN_FILE.exists():
            raise ValueError("Connect the Discord bot to send this message.")
        if answer_memory.claim(continuation["id"]):
            emit("answered", id=continuation["id"])
            cmd = f"Discord DM {previous['recipient']}: {previous['text']}"
            return discord_dm.send_dm(discord_dm.DM.fullmatch(cmd), emit, lambda: answer_memory.record_action(
                prompt, "Discord accepted message", {k: previous[k] for k in ("app","recipient","text","alias") if k in previous}))
        emit("answered", id=continuation["id"])
        emit("done", label="Already submitted")
        return

    if previous.get("stage") == "create_tool":
        emit("status", label="Checking and saving the proposed tool")
        name = skills.install(prompt, continuation)
        emit("answered", id=continuation["id"])
        emit("reply", text=f"Created {name}. Try your prompt again to use it.")
        emit("done", label="Tool saved", completed=True)
        return
    decision, facts = planner.prepare(prompt, continuation, gemini, emit, SITES, SETTINGS, direct=True)
    if decision["state"] == "question":
        fix = answer_memory.ask(prompt, decision["question"], continuation["thread"] if continuation else None,
                                draft={"stage": "collect",
                                       "reference": decision.get("reference"), "facts": facts, "alias": decision.get("alias", "")},
                                previous=continuation["id"] if continuation else None)
        if continuation:
            emit("answered", id=continuation["id"])
        if not fix:
            emit("done", label="Already continued")
            return
        emit("status", label="Gemini needs more information", help={"reason": decision["reason"], "fix": fix})
        emit("done", label="Answer needed")
        return
    if continuation:
        emit("answered", id=continuation["id"])
        if not answer_memory.claim(continuation["id"]):
            emit("done", label="Already continued")
            return
    if decision["state"] in ("chat", "remember", "memories", "recall", "forget"):
        text = decision["text"] if decision["state"] == "chat" else answer_memory.manage(decision, prompt)
        emit("reply", text=text)
        emit("done", label="Done", completed=True)
        return
    if decision["state"] == "unavailable":
        help_data = {"reason": decision["reason"]}
        setting = decision.get("setting")
        if isinstance(setting, str) and setting in SETTINGS:
            help_data["fix"] = {"kind": "settings", "id": setting, "label": "Open " + SETTINGS[setting][0]}
        emit("status", label="Request paused", help=help_data)
        emit("reply", text=decision["reason"])
        emit("done", label="Steps skipped")
        return
    steps = decision["steps"]
    emit("status", label=f"Information collected · Executing {len(steps)} planned step(s)")
    opened = skipped = failed = found = 0
    draft_opened = gmail_opened = playback_requested = False
    for index, step in enumerate(steps, 1):
        prefix = f"Step {index}/{len(steps)}"
        if step[0] == "answer":
            emit("reply", text=step[1]["text"])
            for ident in step[1]["facts"]:
                emit("reply", text=facts[ident]["link"])
            answer_memory.record_action(prompt, "Answered question", {"text": step[1]["text"]})
            found += 1
            continue
        if step[0] == "open_channel":
            item = facts[step[1]]
            target = ("YouTube channel " + item["title"], item["link"])
        elif step[0] in ("show_result", "play_video"):
            item = facts[step[1]]
            emit("reply", text=item["text"])
            emit("reply", text=item["link"])
            if step[0] == "show_result":
                answer_memory.record_action(prompt, "Displayed result", {"title": item["title"], "link": item["link"]})
                found += 1
                continue
            target = ("YouTube video", item["link"] + "&autoplay=1")
        elif step[0] == "message_ready" and isinstance(step[1], messaging.Ready):
            state = step[1]
            if state.get("alias"):
                answer_memory.remember_contact(state["app"], state["alias"], state["recipient"])
            if state["app"] == "discord":
                connected = discord_dm.TOKEN_FILE.exists()
                pending = answer_memory.ask(prompt, "Send this Discord message?", draft=dict(state, stage="dispatch"))
                fix = {"kind": "send" if connected else "connection", "id": "discord_dm",
                       "requestId": pending["id"], "label": "Send Discord message"}
                emit("status", label=f"{prefix} · " + ("Message ready" if connected else "Discord connection needed"),
                     help={"reason": f"Discord DM to {state['recipient']}", "preview": state["text"], "fix": fix})
                skipped += 1
                continue
            target = ("Gmail draft", messaging.gmail_url(state))
        else:
            if step[0] == "whatsapp_draft" and step[1].get("alias") and step[1]["number"]:
                answer_memory.remember_contact("whatsapp", step[1]["alias"], step[1]["number"])
            target = destination(step)
        name, url = target
        emit("status", label=f"{prefix} opening {name}")
        try:
            launched = webbrowser.open_new_tab(url)
        except OSError:
            launched = False
        if launched:
            opened += 1
            if step[0] == "whatsapp_draft":
                draft = step[1]
                details = {"app": "whatsapp", "recipient": "+" + draft["number"] if draft["number"] else "",
                           "alias": draft.get("alias", ""), "text": draft["text"]}
            elif step[0] == "message_ready":
                details = dict(step[1])
            elif step[0] in ("open_channel", "play_video"):
                details = {"title": item["title"], "link": item["link"]}
            else:
                details = {"value": step[1]}
            answer_memory.record_action(prompt, "Opened " + name, details)
            if step[0] == "play_video":
                playback_requested = True
                emit("status", label=f"{prefix} · Opened the watch link and requested playback.")
            elif step[0] == "message_ready":
                gmail_opened = True
                emit("status", label=f"{prefix} opened a Gmail compose link with the recipient and message.")
            elif step[0] == "whatsapp_draft":
                draft_opened = True
                instruction = "Review the chat" if step[1].get("number") else "Choose the contact"
                emit("status", label=f"{prefix} opened the WhatsApp draft link. {instruction} and press Send in WhatsApp.")
            else:
                emit("status", label=f"{prefix} sent {name} to your browser")
        else:
            failed += 1
            emit("status", label=f"{prefix} failed to launch {name}")
    summary = f"{opened} launched · {skipped} skipped · {failed} failed"
    if found:
        summary = f"{found} found · {summary}"
    emit("reply", text=summary)
    label = "Done"
    if failed:
        label = "Step failed"
    elif skipped:
        label = "Steps skipped"
    elif playback_requested:
        label = "Playback requested"
    elif gmail_opened:
        label = "Finish in Gmail"
    elif draft_opened:
        label = "Finish in WhatsApp"
    emit("done", label=label, completed=not (failed or skipped or gmail_opened or draft_opened))


class Handler(SimpleHTTPRequestHandler):
    def list_directory(self, path):
        self.send_error(404)

    def do_POST(self):
        origin = f"http://127.0.0.1:{self.server.server_port}"
        if self.headers.get("Origin") != origin or self.headers.get("Host") != origin[7:]:
            return self.send_error(403)
        if self.path not in ("/chat", "/discord/connect", "/fix/settings", "/answer", "/history/clear", "/approve", "/library") or self.headers.get_content_type() != "application/json":
            return self.send_error(400)
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 32768:
                return self.send_error(413)
            payload = json.loads(self.rfile.read(size))
            if not isinstance(payload, dict):
                return self.send_error(400)
            if self.path == "/history/clear":
                try:
                    answer_memory.clear_task_history()
                    agent.clear()
                except sqlite3.Error:
                    return self.send_error(503)
                self.send_response(204)
                self.end_headers()
                return
            if self.path == "/library":
                try:
                    code, result = library.handle(payload)
                except sqlite3.Error:
                    code, result = 503, {"message": "Jarvis couldn't open its local database."}
                body = json.dumps(result).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)
                return
            if self.path == "/approve":
                ok = isinstance(payload.get("id"), str) and agent.decide(payload["id"], payload.get("decision"))
                self.send_response(204 if ok else 404)
                self.end_headers()
                return
            if self.path == "/fix/settings":
                setting = payload["id"]
                if not isinstance(setting, str) or setting not in SETTINGS:
                    return self.send_error(400)
                try:
                    os.startfile(SETTINGS[setting][1])
                    self.send_response(204)
                except OSError:
                    self.send_response(503)
                self.end_headers()
                return
            if self.path == "/discord/connect":
                try:
                    name = discord_dm.connect(payload["token"])
                    result = {"message": "Connected as " + name}
                    code = 200
                except (ValueError, OSError, TimeoutError) as error:
                    result = {"message": str(error) if isinstance(error, ValueError) else "Windows could not save the connection."}
                    code = 400
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps(result).encode())
                return
            is_answer = self.path == "/answer"
            if is_answer:
                if not isinstance(payload.get("id"), str) or not re.fullmatch("[a-f0-9]{32}", payload["id"]):
                    return self.send_error(400)
            prompt = payload["answer" if is_answer else "prompt"]
            if not isinstance(prompt, str) or not 0 < len(prompt.strip()) <= 4000:
                return self.send_error(400)
        except (ValueError, KeyError, TypeError):
            return self.send_error(400)
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()

        def emit(kind, **fields):
            self.wfile.write((json.dumps({"type": kind, **fields}) + "\n").encode())
            self.wfile.flush()

        try:
            if is_answer:
                saved = answer_memory.save(payload["id"], prompt.strip())
                emit("answer_saved", id=saved["id"])
                emit("status", label="Answer saved on this PC")
                if saved["resumed"]:
                    emit("answered", id=saved["id"])
                    emit("reply", text="This step was already continued.")
                    emit("done")
                else:
                    execute(saved["task"], emit, saved)
            elif os.environ.get("JARVIS_CLASSIC"):
                execute(prompt, emit)
            else:
                agent.run(prompt, emit)
        except sqlite3.Error:
            emit("error", message="Jarvis could not access the local answer database. Check disk space and folder access.")
        except HTTPError as error:
            detail = {503: "Google is temporarily unavailable. Try again shortly.", 429: "Check your Gemini quota or retry later.", 403: "Check API key permissions.", 400: "Check your Gemini API key.", 404: "The requested model is unavailable."}.get(error.code, "Please try again.")
            emit("error", message=f"Gemini returned HTTP {error.code}. {detail}")
        except URLError as error:
            if isinstance(error.reason, socket.gaierror):
                emit("error", message="Windows could not find the Gemini server. Check your internet connection or DNS settings, then retry.")
                return
            emit("error", message=f"Gemini connection failed: {error.reason}")
        except TimeoutError as error:
            emit("error", message=f"Gemini connection failed: {getattr(error, 'reason', error)}")
        except (BrokenPipeError, ConnectionResetError):
            return
        except (json.JSONDecodeError, KeyError, IndexError, TypeError):
            emit("error", message="Gemini returned an unreadable plan. Try again.")
        except ValueError as error:
            emit("error", message=str(error))


if __name__ == "__main__":
    frontend = ROOT / "frontend/project/out"
    if not (frontend / "index.html").exists():
        raise SystemExit("Missing frontend/project/out/index.html")
    with ThreadingHTTPServer(("127.0.0.1", 0), partial(Handler, directory=str(frontend))) as server:
        url = f"http://127.0.0.1:{server.server_port}/"
        print(url, flush=True)
        server.serve_forever()





