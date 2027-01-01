"""Getting urPal's own listener (own_ear.py): Cohere Transcribe and the library that runs it, only when the user presses Download. Both come from fixed addresses, and nothing of them is
used before its SHA-256 is the one written here. The page asks for `now()` while it goes on."""
import shutil
import tarfile
import threading
import time

import agent
import answer_memory
import library
import live_mode
import own_ear

MODEL = {"urls": ["https://huggingface.co/handy-computer/cohere-transcribe-2.0-nano-gguf/resolve/e964315c3683c5c767418452ccce0819f455ac11/" + own_ear.MODEL],
         "sha256": "96685bb54510d43e6cd7c729d02931a232466721cc4de3cec5d5d4f3438bcf81", "size": 334728224}
LIBRARY = {"urls": ["https://github.com/handy-computer/transcribe.cpp/releases/download/v0.6.0/transcribe-native-0.6.0-windows-x86_64-cpu-vulkan.tar.gz"],
           "sha256": "d30604227513b5b6545544940806379b5d4e2349efd47265d4db6611cdab453f", "size": 18044508}
SIZE = MODEL["size"] + LIBRARY["size"]
ROOM = 2 * SIZE  # free space it wants
WAKES = 30  # seconds the finished listener gets to start

job = {"state": "", "got": 0, "message": ""}  # state: "" nothing yet, getting, starting, ready, stuck (everything is there and it doesn't start), failed
lock = threading.Lock()
stopped = threading.Event()


class Stopped(Exception):
    """The user pressed Cancel."""


def folder():
    return agent.DATA / "cohere"


def wanted():
    """Whether the user has it on."""
    return answer_memory.setting("own_ear", "on") == "on"


def now():
    knows = next((one.split("-")[0] for one in live_mode.languages()), "en") in own_ear.KNOWS
    return {"there": own_ear.there(folder()), "on": wanted(), "knows": knows, "size": SIZE, **job}


def choose(on):
    answer_memory.set_setting("own_ear", "on" if on else "off")
    return now()


def get():
    """Starts the download; one at a time. Returns at once."""
    with lock:
        if job["state"] in ("getting", "starting"):
            return now()
        stopped.clear()
        job.update(state="getting", got=0, message="")
        threading.Thread(target=_get, daemon=True, name="urPal gets its listener").start()
    return now()


def stop():
    stopped.set()
    return now()


def _checked(what, target, before):
    """One file, written beside its place and put there only when it's the right one."""
    def more(size):
        if stopped.is_set():
            raise Stopped
        job["got"] = before + size
    target.parent.mkdir(parents=True, exist_ok=True)
    coming = target.with_name(target.name + ".part")
    try:
        size, digest = library.fetch_setup(what, coming, more)
        if size != what["size"] or digest != what["sha256"]:
            raise ValueError("other bytes than expected")
        coming.replace(target)
    finally:
        coming.unlink(missing_ok=True)


def _unpack(packed, into):
    """Only the library's own .dll files for the processor, by their names, whatever folders they're in."""
    into.mkdir(parents=True, exist_ok=True)
    found = 0
    with tarfile.open(packed, "r:gz") as files:
        for one in files:
            name = one.name.replace("\\", "/").rsplit("/", 1)[-1].lower()
            if one.isfile() and name.endswith(".dll") and name != "transcribe.dll" and name.startswith("ggml") and "vulkan" not in name:
                (into / name).write_bytes(files.extractfile(one).read())
                found += 1
            elif one.isfile() and name == "transcribe.dll":
                last = files.extractfile(one).read()
    if not found:
        raise ValueError("no library in it")
    (into / "transcribe.dll").write_bytes(last)  # the last one: with it everything counts as there


def _get():
    problem = "The download didn't finish. Check your internet and try again."
    place = folder()
    try:
        place.mkdir(parents=True, exist_ok=True)
        if shutil.disk_usage(place).free < ROOM:
            problem = "There isn't enough room on this PC. It needs 1 GB free."
            raise OSError("no room")
        if not (place / "lib" / "transcribe.dll").is_file():
            packed = place / "library.tar.gz"
            _checked(LIBRARY, packed, 0)
            problem = "Windows or a virus scanner didn't let urPal save it. Try again."
            _unpack(packed, place / "lib")
            packed.unlink()
            problem = "The download didn't finish. Check your internet and try again."
        if not (place / "model" / own_ear.MODEL).is_file():
            _checked(MODEL, place / "model" / own_ear.MODEL, LIBRARY["size"])
        job.update(state="starting", got=SIZE)
        choose(True)
        ear, until = own_ear.start(place, live_mode.languages()), time.time() + WAKES
        while ear and not ear.ready and not ear.over and time.time() < until:
            time.sleep(0.05)
        works = bool(ear and ear.ready)
        if not agent.VOICE_ON.is_set():
            own_ear.stop_later()
        job.update(state="ready" if works else "stuck", message="" if works else "It's downloaded, but it didn't start. Restart urPal and it will try again.")
        agent.log_line(f"OWN EAR downloaded and checked, {'it works' if works else 'but it does not start'}")
    except Stopped:
        job.update(state="", got=0)
    except Exception as error:  # the page says what went wrong, the log says why
        agent.log_line(f"OWN EAR not downloaded: {problem} | {type(error).__name__}: {str(error)[:200]}")
        job.update(state="failed", got=0, message=problem)
