"""Imported first by every test file: urPal's data folder (%LOCALAPPDATA%\\Jarvis: the key, task history, settings
and the task log) points at a fresh temporary folder, so running the tests never reads or changes the real ones."""
import os
import sys
import tempfile

# The app reads where its data is when it's loaded. Loaded before this file, it has the real folder: a script that did so
# reset the user's own settings and wrote 579 test lines to the real log.
if not os.environ.get("URPAL_TEST_DATA") and {"agent", "answer_memory", "folders", "library"} & set(sys.modules):
    sys.exit("The app was loaded before tests/_isolate.py, so the tests would change urPal's real data. Import _isolate first.")

if not os.environ.get("URPAL_TEST_DATA"):
    os.environ["URPAL_TEST_DATA"] = tempfile.mkdtemp(prefix="urpal-tests-")
os.environ["LOCALAPPDATA"] = os.environ["URPAL_TEST_DATA"]

# Tests never look at what has the keyboard on the real screen: one found a real message in an open Notepad window and
# closed it. A test that needs a focus patches this itself.
import ui_tree  # noqa: E402

ui_tree.focus_info = lambda: None
ui_tree.selected_now = lambda *a, **k: None  # nor what's selected there
ui_tree.focused_box = ui_tree.focused_value = lambda: None  # nor the box there and its words: a test failed while somebody wrote a message in another app
ui_tree.picture_at = lambda x, y: None  # nor what's at a spot there
ui_tree.language_at = lambda x, y: 0  # nor the language of what's at a spot there: eleven tests failed while an app was open that says it has none

# Nor ask anything on the internet: a test with a made-up key waited 9 s for an answer about it. This computer itself is fine.
import urllib.parse  # noqa: E402
import urllib.request  # noqa: E402

real_urlopen = urllib.request.urlopen


def only_here(url, *args, **more):
    host = urllib.parse.urlsplit(getattr(url, "full_url", url)).hostname
    if host not in ("127.0.0.1", "localhost", "::1"):
        raise OSError(f"tests don't go on the internet: {host}")
    return real_urlopen(url, *args, **more)


urllib.request.urlopen = only_here

# Nor whether the real microphone is muted.
import mic  # noqa: E402

mic.real_muted = mic.muted
mic.muted = lambda: False


# What a task did is written down at once, not behind it: the folder of a test was gone by then, or still held open.
import past_tasks  # noqa: E402

past_tasks.later = lambda write: write()


def voice(loudness=6000, high=150):
    """100 ms that sound like somebody speaking: a tone with overtones. A flat, loud sound has no pitch and isn't taken for speech."""
    import array
    import math
    return array.array("h", [int(loudness * (math.sin(at) + 0.5 * math.sin(2 * at) + 0.3 * math.sin(3 * at)) / 1.8)
                             for at in (2 * math.pi * high * n / mic.RATE for n in range(mic.PIECE // 2))]).tobytes()


VOICE = voice()

# Nor press real keys or move and click the real mouse: a test whose key press got further than it meant to sent a
# real ctrl+tab to the window in front. Every way urPal sends input goes through these, so here they go nowhere.
# A test that checks what would be sent patches the function above them, as before.
import desktop_apps  # noqa: E402
import desktop_keys  # noqa: E402

# Nor read the text in the real window in front: with a Notepad there holding text, two tests took it for the user's
# own document and failed, only when run with that window open.
desktop_apps.control_text = lambda *a, **k: None
desktop_apps.focus_is_document = lambda *a, **k: False
desktop_apps.urpal_at = lambda *a, **k: None  # nor make the real island dive away
desktop_keys.keep_clipboard, desktop_keys.put_back = lambda: {}, lambda kept: True  # nor take what the user copied off the real clipboard and put it back
desktop_keys.open_clipboard = lambda: False

# Nor open a real program, folder or page: a step that began to open its app by itself opened Notepad windows on the user's screen.
import subprocess  # noqa: E402
import webbrowser  # noqa: E402

real_popen = subprocess.Popen


class _Popen(real_popen):
    def __init__(self, args, *more, **named):
        program = args if isinstance(args, str) else str(args[0])
        if os.path.basename(program).casefold().startswith("explorer"):
            raise AssertionError(f"This test would open a real window: {args}. Patch what opens it.")
        super().__init__(args, *more, **named)


def _no_page(url, *more, **named):
    raise AssertionError(f"This test would open a real page: {url}. Patch what opens it.")


subprocess.Popen = _Popen
webbrowser.open = webbrowser.open_new = webbrowser.open_new_tab = _no_page

for _user32 in {id(m.user32): m.user32 for m in (desktop_apps, desktop_keys)}.values():
    for _name in ("keybd_event", "mouse_event", "SendInput", "SetCursorPos"):
        setattr(_user32, _name, lambda *a, **k: 1)
