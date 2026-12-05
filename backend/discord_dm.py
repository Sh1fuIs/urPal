import json
import os
import re
import subprocess
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

TOKEN_FILE = Path(os.environ["LOCALAPPDATA"]) / "Jarvis" / "discord.bot"
DM = re.compile(r"Discord DM ([0-9]{15,20}):\s*(.+)", re.I | re.S)


def protect(value, decrypt=False):
    script = "Add-Type -AssemblyName System.Security; $v=[Console]::ReadLine();"
    if decrypt:
        script += "[Text.Encoding]::UTF8.GetString([Security.Cryptography.ProtectedData]::Unprotect([Convert]::FromBase64String($v),$null,'CurrentUser'))"
    else:
        script += "[Convert]::ToBase64String([Security.Cryptography.ProtectedData]::Protect([Text.Encoding]::UTF8.GetBytes($v),$null,'CurrentUser'))"
    program = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    result = subprocess.run([str(program), "-NoProfile", "-NonInteractive", "-Command", script],
                            input=value, capture_output=True, text=True, timeout=12,
                            creationflags=subprocess.CREATE_NO_WINDOW)
    if result.returncode or not result.stdout.strip():
        raise ValueError("Windows could not access the saved Discord connection.")
    return result.stdout.strip()


def api(token, path, body=None):
    request = Request("https://discord.com/api/v10/" + path,
                      data=None if body is None else json.dumps(body).encode(),
                      headers={"Authorization": "Bot " + token, "Content-Type": "application/json",
                               "User-Agent": "JarvisDesktop/1.0"})
    try:
        with urlopen(request, timeout=20) as response:
            return json.load(response)
    except HTTPError as error:
        raise ValueError({401: "Discord rejected the bot token. Connect again with a current token.",
                          403: "Discord blocked this DM. Check the shared server and recipient’s DM settings.",
                          429: "Discord is rate limiting requests. Try again later."}.get(error.code, f"Discord returned HTTP {error.code}.")) from None
    except (TimeoutError, URLError):
        raise ValueError("Discord could not be reached. Check your connection.") from None


def connect(token):
    if not isinstance(token, str) or not re.fullmatch(r"[A-Za-z0-9_.-]{20,300}", token):
        raise ValueError("Paste a Discord bot token from the Developer Portal.")
    identity = api(token, "users/@me")
    if not identity.get("bot"):
        raise ValueError("Choose a bot account.")
    TOKEN_FILE.parent.mkdir(exist_ok=True, parents=True)
    import tempfile
    with tempfile.NamedTemporaryFile(mode="w", dir=TOKEN_FILE.parent, delete=False) as temp:
        temp.write(protect(token))
    os.replace(temp.name, TOKEN_FILE)
    return identity["username"]


def help_text():
    return {"reason": "Jarvis sends direct messages through a connected Discord bot.",
            "next": "Discord DM USER_ID: your message", "fix": {"kind": "connection", "id": "discord_dm", "label": "Connect Discord bot"},
            "support": "Replace USER_ID with the recipient’s numeric Discord ID. In Discord, enable Developer Mode under Advanced settings, then right-click the recipient and choose Copy User ID."}


def send_dm(match, emit, on_accepted=None):
    recipient, content = match.groups()
    if not TOKEN_FILE.exists():
        emit("status", label="Skipped · Connect your Discord bot", help=help_text())
    elif len(content) > 2000 or not content.strip():
        raise ValueError("Enter a Discord message between 1 and 2,000 characters.")
    else:
        emit("status", label="Sending your Discord DM")
        token = protect(TOKEN_FILE.read_text(), decrypt=True)
        channel = api(token, "users/@me/channels", {"recipient_id": recipient})
        api(token, f"channels/{channel['id']}/messages", {"content": content, "allowed_mentions": {"parse": []}})
        if on_accepted:
            on_accepted()
        emit("reply", text="Discord accepted your message.")
        emit("done", completed=True)
        return
    emit("done", completed=False)
