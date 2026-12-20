"""The microphone, for talking to Fast urPal: 16 kHz mono 16-bit sound in 100 ms pieces, through Windows' own
waveIn (no extra packages). It's on only while a spoken task runs; Windows shows its microphone-in-use icon meanwhile.
Works while urPal's window doesn't have focus: the sound comes from the device, not from a window.
"""
import array
import collections
import ctypes
import ctypes.wintypes as w
import queue
import threading
import time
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


class Pieces:
    """Cuts what the user says into pieces, so Gemini can start on the first while the rest is still being said.
    Gemini's own listening waits for the end: "open YouTube ... and search for cats" began 2 s after the last word.
    The first piece ends at a short pause (FIRST). What's said while Gemini decides on it waits here, because a new
    piece makes Gemini drop the step it was deciding; the rest then goes as one piece, ended by a longer pause (REST).
    It goes by how loud the sound is against the room, never by words."""
    FIRST, REST = 3, 5      # pieces of 100 ms: the quiet that ends the first piece, and the ones after it
    STARTS = 2              # loud pieces of the last 3 that make speech: a single click or tap isn't
    BEFORE = 4              # pieces kept from before that, so the first word is whole
    LONGEST = 100           # 10 s without a pause: a video or a fan, not a person; it's ended so Gemini can answer
    HOLD = 1.8              # seconds the next piece waits for Gemini's answer to the last, at most
    OVER = 1.6              # seconds of quiet that end a request: a breath in the middle of one is shorter
    UNHEARD = 4.0           # seconds a piece without words holds back what Gemini does
    QUIETEST = 60          # average loudness that's never speech

    def __init__(self, send, mark, on_start=None, busy=lambda: False):
        self.send, self.mark, self.on_start, self.busy = send, mark, on_start, busy
        self.room, self.recent, self.waiting = self.QUIETEST, collections.deque(maxlen=self.BEFORE), collections.deque()
        self.speaking, self.first, self.quiet, self.gap, self.length = False, True, 99, 0, 0
        self.count = self.known = 0  # pieces so far, and how many of them Gemini has written down
        self.ended = 0     # when the last one ended
        self.resting = False
        self.meanwhile = None  # who gets the sound while no session listens (agents.Ears)
        self.missed = collections.deque(maxlen=30)  # 3 s: what's said while the next session opens
        self.deciding = 0  # when the last piece went to Gemini, until it has answered

    def loud(self, sound):
        """Louder than the room: its level follows the quietest moments at once and noise that stays slowly."""
        samples = array.array("h", sound[:len(sound) // 2 * 2])
        level = sum(map(abs, samples)) // len(samples) if samples else 0
        self.level, is_loud = level, level > max(self.QUIETEST, 3 * self.room)
        self.room = level if level < self.room else self.room * 1.01 + 1
        return is_loud

    def rest(self):
        """The agents work and no session listens: the sound goes to `meanwhile`."""
        self.missed.clear()
        self.resting = True

    def resume(self, send, mark):
        """A new session listens, with nothing left over from before."""
        self.send, self.mark = send, mark
        self.recent.clear()
        self.waiting.clear()
        self.speaking, self.first, self.quiet, self.gap, self.length = False, True, 99, 0, 0
        self.waiting.extend((sound, self.loud(sound)) for sound in list(self.missed))  # begun before it was ready
        self.known, self.deciding, self.resting = self.count, 0, False

    def __call__(self, sound):
        if self.resting:
            listener = self.meanwhile
            return listener(sound) if listener else self.missed.append(sound)
        try:
            self._hear(sound)
        except OSError:
            if not self.resting:  # else: its session was closed for the agents just now
                raise

    def _hear(self, sound):
        loud = self.loud(sound)
        self.quiet = 0 if loud else self.quiet + 1
        self.waiting.append((sound, loud))
        if self.deciding and (self.busy() or time.time() - self.deciding < self.HOLD):
            return
        self.deciding = 0
        while self.waiting and not self.deciding:
            self._pass_on(*self.waiting.popleft())
        if not self.speaking and not self.deciding and self.quiet >= self.REST:
            self.first = True  # what comes next is a new request

    def _pass_on(self, sound, loud):
        if not self.speaking:
            self.recent.append((sound, loud))
            if sum(was for _, was in list(self.recent)[-3:]) < self.STARTS:
                return
            self.speaking, self.gap, self.length = True, 0, 0
            self.count += 1
            self.mark("activityStart")
            if self.on_start:
                self.on_start()
            for earlier, _ in self.recent:
                self.send(earlier)
            self.recent.clear()
            return
        self.send(sound)
        self.gap, self.length = 0 if loud else self.gap + 1, self.length + 1
        if self.length >= self.LONGEST:
            self.room = max(self.room, self.level / 2)  # it's the room that is this loud, until a quieter moment
        if self.gap >= (self.FIRST if self.first else self.REST) or self.length >= self.LONGEST:
            self.speaking, self.first, self.deciding = False, False, time.time()
            self.ended = self.deciding
            self.mark("activityEnd")

    def talking(self):
        """The user is speaking now, or has said something Gemini hasn't been given yet."""
        return self.speaking or sum(loud for _, loud in list(self.waiting)) >= self.STARTS

    def finished(self):
        """True once the user has been quiet for OVER seconds since their last piece; False as soon as they say more.
        Only for what can't be taken back once it starts: it waits for what's left of that time."""
        while not (self.talking() or self.unheard()):
            if time.time() - self.ended >= self.OVER:
                return True
            time.sleep(0.03)
        return False

    def awaited(self):
        """The last piece is with Gemini and it hasn't answered yet (for HOLD at most)."""
        return bool(self.deciding) and time.time() - self.deciding < self.HOLD

    def words_came(self):
        """Gemini wrote down what it heard. While a piece is still being said, those are the words of the one before."""
        self.known = max(self.known, self.count - bool(self.speaking))

    def unheard(self):
        """Gemini hasn't written down the last piece yet, so whatever it does now was decided without it. Not for
        longer than UNHEARD: a noise has no words."""
        return self.known < self.count and time.time() - self.ended < self.UNHEARD

    def answered(self):
        """Gemini is done with the last piece: what was said meanwhile can go."""
        self.deciding = 0

    def turn_ended(self):
        """Gemini's turn ended. Before it has heard the last piece, that's the turn the piece cut off, not its answer:
        taken as one, the next words went too early and were lost ("don't delete it")."""
        if not self.unheard():
            self.answered()

    def carry_on(self):
        """An action's result just went to Gemini: give it a moment to end its turn before the next piece."""
        if self.deciding:
            self.deciding = time.time() - self.HOLD / 2


class Playing:
    """Whether the PC plays sound right now (a video, music, a call), from Windows' own level meter. One thread only."""
    FROM, AFTER = 0.002, 1.0  # a level that can be heard; seconds it still counts after that (echo, a pause in the speech)

    def __init__(self):
        from clean_mic import GUID, call
        self.call, self.last, self.meter = call, 0, None
        ole, P = ctypes.OleDLL("ole32"), ctypes.c_void_p
        finder, device, meter, which = P(), P(), P(), GUID("C02216F6-8C67-4B5B-9D00-D008E73E0064")
        ole.CoCreateInstance(ctypes.byref(GUID("BCDE0395-E52F-467C-8E3D-C4579291692E")), None, 23,
                             ctypes.byref(GUID("A95664D2-9614-4F35-A746-DE8DB63617E6")), ctypes.byref(finder))
        try:
            call(finder, 4, (ctypes.c_int, 0), (ctypes.c_int, 0), (P, ctypes.addressof(device)))
            try:
                call(device, 3, (P, ctypes.addressof(which)), (w.DWORD, 23), (P, None), (P, ctypes.addressof(meter)))
            finally:
                call(device, 2)
        finally:
            call(finder, 2)
        self.meter = meter

    def now(self):
        peak = ctypes.c_float()
        self.call(self.meter, 3, (ctypes.c_void_p, ctypes.addressof(peak)))
        if peak.value > self.FROM:
            self.last = time.time()
        return time.time() - self.last < self.AFTER

    def close(self):
        if self.meter:
            self.call(self.meter, 2)
            self.meter = None


class WithoutThePC:
    """The microphone without the PC's own sound: urPal took a YouTube video's words for the user's. While the PC plays
    something, what Windows' echo filter (clean_mic.py) gives goes on in place of the plain microphone; else the plain one, as
    always, because the filter gives nothing while the speakers are quiet. Without the filter: the plain one."""
    GAP = 0.6  # seconds the filter may give nothing while the PC plays, before the plain microphone takes over: never deaf
    TRIES = 5  # starts that fail in a row before it's taken as a PC without the filter

    def __init__(self, on_sound):
        self.on_sound, self.over, self.playing, self.heard = on_sound, threading.Event(), False, 0
        self.thread = threading.Thread(target=self._read, daemon=True)
        self.thread.start()

    def plain(self, sound):
        if not (self.playing and time.time() - self.heard < self.GAP):
            self.on_sound(sound)

    def _read(self):
        """Windows' filter gives up with an error after some seconds without any PC sound, and when the speakers change
        (headphones). It was never started again, so every video played after a quiet moment was heard as the user."""
        failed = 0  # times in a row it didn't even start
        while not self.over.is_set():
            clean = meter = None
            worked = False
            try:
                import clean_mic
                clean = clean_mic.CleanMic(WAVEFORMATEX(WAVE_FORMAT_PCM, 1, RATE, RATE * 2, 2, 16, 0))
                clean.open()
                meter, kept = Playing(), b""
                while not self.over.wait(0.02):
                    sound = clean.read()
                    worked, kept = True, kept + sound
                    playing = meter.now()
                    if playing and not self.playing:
                        self.heard = time.time()  # its first sound is on its way: not the plain one meanwhile
                    self.playing = playing
                    while len(kept) >= PIECE:
                        self.heard = time.time()
                        if self.playing:
                            self.on_sound(kept[:PIECE])
                        kept = kept[PIECE:]
            except Exception as error:  # noqa: BLE001 - no filter on this PC: the plain microphone
                self.failed = error
            finally:
                for thing in (meter, clean):
                    try:
                        if thing:
                            thing.close()
                    except OSError:
                        pass
            failed = 0 if worked else failed + 1
            if failed >= self.TRIES:
                break
            if failed:
                self.over.wait(0.5)
        self.playing = False

    def stop(self):
        self.over.set()
        self.thread.join(1)


class Mic:
    """Calls on_sound(bytes) with each 100 ms of sound from the default microphone until stop()."""

    def __init__(self, on_sound):
        self.on_sound = on_sound
        self.over = threading.Event()
        self.thread = self.without_pc = None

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
        self.without_pc = WithoutThePC(self.on_sound)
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
                    self.without_pc.plain(sound)
                except OSError:  # the Live session is gone
                    self.over.set()

    def stop(self):
        self.over.set()
        if self.thread is None:
            return
        self.thread.join(1)
        self.without_pc.stop()
        self.lib.waveInReset(self.handle)
        size = ctypes.sizeof(WAVEHDR)
        for header in self.headers:
            self.lib.waveInUnprepareHeader(self.handle, ctypes.byref(header), size)
        self.lib.waveInClose(self.handle)
        self.thread = None
