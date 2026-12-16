"""The microphone, for talking to Fast urPal: 16 kHz mono 16-bit sound in 100 ms pieces, through Windows' own
waveIn (no extra packages). It's on only while a spoken task runs; Windows shows its microphone-in-use icon meanwhile.
Works while urPal's window doesn't have focus: the sound comes from the device, not from a window.
"""
import ctypes
import ctypes.wintypes as w
import threading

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
