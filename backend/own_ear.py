"""urPal's own listener: Cohere Transcribe writes down what the user says, on this PC. Nothing is sent anywhere. It works only when its files are there.

It runs in a process of its own, this same file: a fault in the speech library, or a PC that's too busy for it, never touches urPal. It uses the processor only: a graphics card
needed up to 28 s the first time, and it's what a game wants. The sound goes there as 16 kHz, 16 bit, mono, each part with its length before it, and the words come back the same way."""
import array
import collections
import ctypes as C
import os
import struct
import subprocess
import sys
import threading
import time
from pathlib import Path

MODEL = "cohere-transcribe-2.0-nano-Q4_K_M.gguf"
KNOWS = {"en", "de", "fr", "it", "es", "pt", "el", "nl", "pl", "ar", "vi", "zh", "ja", "ko"}  # it has to be told which one it hears
THREADS = 4  # more made it slower
QUIET = 4800  # 0.3 s of silence behind every sound: it's asked at the first pause, and without this it lost the ends of some words
IDLE = 600  # seconds after voice mode until it gives its memory back


class Load(C.Structure):
    _fields_ = [("struct_size", C.c_uint64), ("backend", C.c_int), ("device", C.c_void_p), ("no_mmap", C.c_bool), ("metadata_only", C.c_bool)]


class Session(C.Structure):
    _fields_ = [("struct_size", C.c_uint64), ("n_threads", C.c_int), ("kv_type", C.c_int), ("n_ctx", C.c_int32)]


class Run(C.Structure):
    _fields_ = [("struct_size", C.c_uint64), ("task", C.c_int), ("timestamps", C.c_int), ("pnc", C.c_int), ("itn", C.c_int), ("diarize", C.c_int),
                ("language", C.c_char_p), ("target_language", C.c_char_p), ("keep_special_tags", C.c_bool), ("family", C.c_void_p), ("spec_k_drafts", C.c_int32),
                ("vocabulary", C.POINTER(C.c_char_p)), ("n_vocabulary", C.c_int32), ("prompt", C.c_char_p), ("prefix", C.c_char_p), ("transcript_style", C.c_int)]


class Writer:
    """The speech library itself. Only in the process of its own."""

    def __init__(self, folder, language):
        os.add_dll_directory(str(folder / "lib"))
        self.lib = lib = C.CDLL(str(folder / "lib" / "transcribe.dll"))
        lib.transcribe_status_string.restype = lib.transcribe_full_text.restype = C.c_char_p
        lib.transcribe_abi_struct_size.restype = C.c_size_t
        for which, ours in enumerate((Load, Session, Run)):
            if lib.transcribe_abi_struct_size(which) != C.sizeof(ours):
                raise OSError("another version of the speech library than this was written for")
        self.sure(lib.transcribe_init_backends(str(folder / "lib").encode()))
        load, session, self.run = Load(), Session(), Run()
        lib.transcribe_model_load_params_init(C.byref(load))
        lib.transcribe_session_params_init(C.byref(session))
        lib.transcribe_run_params_init(C.byref(self.run))
        load.backend, session.n_threads, self.run.language = 1, THREADS, language.encode()  # 1: the processor
        self.model, self.session = C.c_void_p(), C.c_void_p()
        self.sure(lib.transcribe_model_load_file(str(folder / "model" / MODEL).encode(), C.byref(load), C.byref(self.model)))
        self.sure(lib.transcribe_session_init(self.model, C.byref(session), C.byref(self.session)))

    def sure(self, status):
        if status:
            raise OSError((self.lib.transcribe_status_string(status) or b"").decode("utf-8", "replace"))

    def words(self, pcm):
        heard = array.array("h", pcm[:len(pcm) // 2 * 2])
        louder = 0.7 / max(3, max(heard, default=0), -min(heard, default=0))  # every microphone as loud as the next
        sound = (C.c_float * (len(heard) + QUIET))(*[one * louder for one in heard])
        self.sure(self.lib.transcribe_run(self.session, sound, C.c_int(len(sound)), C.byref(self.run)))
        return " ".join((self.lib.transcribe_full_text(self.session) or b"").decode("utf-8", "replace").split())


def part(pipe):
    """The next part out of a pipe; None at its end."""
    size = pipe.read(4)
    return pipe.read(struct.unpack("<I", size)[0]) if len(size) == 4 else None


def give(pipe, data):
    pipe.write(struct.pack("<I", len(data)) + data)
    pipe.flush()


def serve(folder, language):
    """The process of its own: ends when urPal does."""
    answers = os.fdopen(os.dup(1), "wb")
    os.dup2(2, 1)  # whatever the library prints is no answer
    writer = Writer(Path(folder), language)
    writer.words(bytes(32000))  # the first one takes longer
    give(answers, b"ready")
    while (pcm := part(sys.stdin.buffer)) is not None:
        try:
            words = writer.words(pcm)
        except OSError:
            words = ""
        give(answers, words.encode())


class Asked:
    """One sound that was given to it, and its words once they're there."""

    def __init__(self, sound, then=None):
        self.sound, self.words, self.done, self.at, self.took, self.then = sound, "", threading.Event(), time.time(), 0, then


class Ear:
    def __init__(self, folder, language):
        self.language, self.next, self.more, self.over, self.ready = language, collections.deque(maxlen=1), threading.Event(), False, False
        self.working = False
        self.took = collections.deque(maxlen=200)
        self.process = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), str(folder), language], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        threading.Thread(target=self._work, daemon=True, name="urPal own ear").start()

    def free(self):
        """Whether it has nothing to do: the words that are shown while somebody speaks never make the ones that count wait."""
        return self.ready and not self.working and not self.next

    def ask(self, sound, then=None):
        """Gives it a sound. Only the newest one waits: an older one was a pause in the middle of the same words. then: called with the words."""
        asked = Asked(sound, then)
        if self.ready and not self.over:
            self.next.append(asked)
            self.more.set()
        else:
            asked.done.set()
        return asked

    def _work(self):
        try:
            self.ready = part(self.process.stdout) == b"ready"
            while self.ready and not self.over:
                self.more.wait()
                self.more.clear()
                while self.next:
                    asked, self.working = self.next.popleft(), True
                    give(self.process.stdin, asked.sound)
                    words = part(self.process.stdout)
                    if words is None:
                        raise OSError("it ended")
                    asked.words, asked.took = words.decode("utf-8", "replace"), time.time() - asked.at
                    self.took.append(asked.took)
                    asked.done.set()
                    self.working = False
                    if asked.then and asked.words:
                        try:
                            asked.then(asked.words)
                        except Exception:  # noqa: BLE001 - only the words on the island: the page may be gone
                            pass
        except (OSError, ValueError):
            pass
        self.close()

    def close(self):
        self.over, self.ready = True, False
        self.more.set()
        self.process.kill()

    def summary(self):
        took = sorted(self.took)
        return f"own listener: {len(took)} times, {took[len(took) // 2]:.2f} s, {took[-1]:.2f} s at most" if took else "own listener: " + ("never asked" if self.ready else "not ready")


here, lock, rest = None, threading.Lock(), None


def there(folder):
    return (folder / "model" / MODEL).is_file() and (folder / "lib" / "transcribe.dll").is_file()


def start(folder, languages):
    """The listener for voice mode, or None when its files aren't there or it doesn't know the user's language. Returns at once: it's ready about a second later."""
    global here, rest
    code = next((one.split("-")[0] for one in languages), "en")
    with lock:
        if rest:
            rest.cancel()
            rest = None
        if code not in KNOWS or not there(folder):
            return None
        if not here or here.over or here.language != code:
            if here:
                here.close()
            try:
                here = Ear(folder, code)
            except OSError:
                here = None
        return here


def stop_later():
    """Voice mode is off: after a while it goes too."""
    global rest

    def go():
        global here
        with lock:
            if here and rest is timer:
                here.close()
                here = None
    with lock:
        if here:
            timer = rest = threading.Timer(IDLE, go)
            timer.daemon = True
            timer.start()


if __name__ == "__main__":
    serve(*sys.argv[1:3])
