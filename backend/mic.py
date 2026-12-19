"""The microphone, for talking to Fast urPal: 16 kHz mono 16-bit sound in 100 ms pieces, through Windows' own
waveIn (no extra packages). It's on only while a spoken task runs; Windows shows its microphone-in-use icon meanwhile.
Works while urPal's window doesn't have focus: the sound comes from the device, not from a window.
"""
import array
import ctypes
import ctypes.wintypes as w
import queue
import threading
import uuid

RATE = 16000
PIECE = RATE * 2 // 10  # bytes in 100 ms
BUFFERS = 6
WAVE_MAPPER = 0xFFFFFFFF  # the default microphone
WAVE_FORMAT_PCM = 1
WHDR_DONE = 0x1


class WAVEFORMATEX(ctypes.Structure):
    _fields_ = [("wFormatTag", w.WORD), ("nChannels", w.WORD), ("nSamplesPerSec", w.DWORD),
                ("nAvgBytesPerSec", w.DWORD), ("nBlockAlign", w.WORD), ("wBitsPerSample", w.WORD), ("cbSize", w.WORD)]


class WAVEHDR(ctypes.Structure):
    _fields_ = [("lpData", ctypes.c_void_p), ("dwBufferLength", w.DWORD), ("dwBytesRecorded", w.DWORD),
                ("dwUser", ctypes.c_size_t), ("dwFlags", w.DWORD), ("dwLoops", w.DWORD),
                ("lpNext", ctypes.c_void_p), ("reserved", ctypes.c_size_t)]


def _winmm():
    lib = ctypes.WinDLL("winmm")
    lib.waveInOpen.argtypes = [ctypes.POINTER(ctypes.c_void_p), ctypes.c_uint, ctypes.POINTER(WAVEFORMATEX),
                               ctypes.c_size_t, ctypes.c_size_t, w.DWORD]
    for name in ("waveInPrepareHeader", "waveInUnprepareHeader", "waveInAddBuffer"):
        getattr(lib, name).argtypes = [ctypes.c_void_p, ctypes.POINTER(WAVEHDR), ctypes.c_uint]
    for name in ("waveInStart", "waveInReset", "waveInClose"):
        getattr(lib, name).argtypes = [ctypes.c_void_p]
    return lib


def muted():
    """True when Windows has the microphone muted (its mute key, or Settings): it opens and sends only silence, so
    voice mode seemed to listen and heard nothing. Only looks, never changes it. False when Windows can't say."""
    def call(thing, slot, *args):
        table = ctypes.cast(thing, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
        kinds = [kind for kind, _ in args]
        return ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *kinds)(table[slot])(thing, *[v for _, v in args])

    def name(text):
        return ctypes.create_string_buffer(uuid.UUID(text).bytes_le, 16)

    P, held, ole = ctypes.c_void_p, [], ctypes.WinDLL("ole32")
    ready = ole.CoInitializeEx(None, 0) >= 0
    try:
        finder, device, volume, answer = P(), P(), P(), w.BOOL()
        if ole.CoCreateInstance(name("BCDE0395-E52F-467C-8E3D-C4579291692E"), None, 23,
                                name("A95664D2-9614-4F35-A746-DE8DB63617E6"), ctypes.byref(finder)) < 0:
            return False
        held.append(finder)
        if call(finder, 4, (ctypes.c_int, 1), (ctypes.c_int, 0), (P, ctypes.addressof(device))) < 0:
            return False  # GetDefaultAudioEndpoint(recording): no microphone
        held.append(device)
        which = name("5CDF2C82-841E-4546-9722-0CF74078229A")
        if call(device, 3, (P, ctypes.addressof(which)), (w.DWORD, 23), (P, None), (P, ctypes.addressof(volume))) < 0:
            return False
        held.append(volume)
        # IAudioEndpointVolume: 14 is SetMute (never call it: one place off muted a real microphone), 15 is GetMute.
        return call(volume, 15, (P, ctypes.addressof(answer))) >= 0 and bool(answer.value)
    except OSError:
        return False
    finally:
        for thing in reversed(held):
            call(thing, 2)
        if ready:
            ole.CoUninitialize()


def loudness(sound):
    """How loud a piece of sound is, 0 (quiet) to 4 (loud), for the bars next to "Listening"."""
    samples = array.array("h", sound[:len(sound) // 2 * 2])
    top = max(max(samples), -min(samples)) if samples else 0
    return sum(top >= step for step in (400, 1200, 3500, 9000))


class Feed:
    """What the microphone hears, on its way to Gemini. Nothing is lost: sound from before the session is ready waits
    here (the mic used to open 1.3 s after the button, and the first words were gone), and a slow connection
    holds up this queue, never the microphone."""
    MOST = 300  # pieces (30 s): a connection further behind than this is as good as gone

    def __init__(self, on_level=None):
        self.waiting, self.on_level, self.level = queue.Queue(), on_level, 0
        self.pieces, self.lost, self.loudest, self.over = 0, 0, 0, False

    def __call__(self, sound):
        self.pieces += 1
        if self.waiting.qsize() >= self.MOST:
            self.lost += 1
        else:
            self.waiting.put(sound)
        level = loudness(sound)
        self.loudest = max(self.loudest, level)
        if level != self.level and self.on_level:
            self.level = level
            self.on_level(level)

    def send_to(self, send):
        """The session is ready: what has waited goes out first, then everything as it comes."""
        while not self.waiting.empty():
            send(self.waiting.get())
        threading.Thread(target=self._send, args=(send,), daemon=True).start()

    def _send(self, send):
        while not self.over:
            try:
                sound = self.waiting.get(timeout=0.5)
            except queue.Empty:
                continue
            try:
                send(sound)
            except OSError:  # the Live session is gone
                return


class Mic:
    """Calls on_sound(bytes) with each 100 ms of sound from the default microphone until stop()."""

    def __init__(self, on_sound):
        self.on_sound = on_sound
        self.over = threading.Event()
        self.thread = None

    def start(self):
        """Opens the microphone. OSError if there's none, or Windows' privacy settings keep apps from it."""
        self.lib = _winmm()
        fmt = WAVEFORMATEX(WAVE_FORMAT_PCM, 1, RATE, RATE * 2, 2, 16, 0)
        self.handle = ctypes.c_void_p()
        failed = self.lib.waveInOpen(ctypes.byref(self.handle), WAVE_MAPPER, ctypes.byref(fmt), 0, 0, 0)
        if failed:
            raise OSError(f"the microphone didn't open (waveIn error {failed})")
        self.memory = [ctypes.create_string_buffer(PIECE) for _ in range(BUFFERS)]
        self.headers = [WAVEHDR(ctypes.cast(m, ctypes.c_void_p), PIECE, 0, 0, 0, 0, None, 0) for m in self.memory]
        size = ctypes.sizeof(WAVEHDR)
        for header in self.headers:
            self.lib.waveInPrepareHeader(self.handle, ctypes.byref(header), size)
            self.lib.waveInAddBuffer(self.handle, ctypes.byref(header), size)
        self.lib.waveInStart(self.handle)
        self.thread = threading.Thread(target=self._read, daemon=True)
        self.thread.start()

    def _read(self):
        size, at = ctypes.sizeof(WAVEHDR), 0
        while not self.over.is_set():
            header = self.headers[at]
            if not header.dwFlags & WHDR_DONE:
                self.over.wait(0.02)
                continue
            sound = ctypes.string_at(self.memory[at], header.dwBytesRecorded)
            header.dwFlags &= ~WHDR_DONE
            if not self.over.is_set():
                self.lib.waveInAddBuffer(self.handle, ctypes.byref(header), size)
            at = (at + 1) % BUFFERS
            if sound:
                try:
                    self.on_sound(sound)
                except OSError:  # the Live session is gone
                    self.over.set()

    def stop(self):
        self.over.set()
        if self.thread is None:
            return
        self.thread.join(1)
        self.lib.waveInReset(self.handle)
        size = ctypes.sizeof(WAVEHDR)
        for header in self.headers:
            self.lib.waveInUnprepareHeader(self.handle, ctypes.byref(header), size)
        self.lib.waveInClose(self.handle)
        self.thread = None
