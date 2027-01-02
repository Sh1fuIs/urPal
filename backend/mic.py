"""The microphone, for talking to Fast urPal: 16 kHz mono 16-bit sound in 100 ms pieces, through Windows' own
waveIn (no extra packages). It's on only while a spoken task runs; Windows shows its microphone-in-use icon meanwhile.
Works while urPal's window doesn't have focus: the sound comes from the device, not from a window.
"""
import array
import collections
import itertools
import ctypes
import ctypes.wintypes as w
import math
import operator
import queue
import struct
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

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


def pc_volume():
    """(how loud the PC plays, 0 to 100, whether it's muted); None when Windows can't say. Only looks. A few ms."""
    def read(volume, call):
        level, off = ctypes.c_float(), w.BOOL()  # IAudioEndpointVolume: 9 is GetMasterVolumeLevelScalar, 15 is GetMute
        if call(volume, 9, (ctypes.c_void_p, ctypes.addressof(level))) < 0 or call(volume, 15, (ctypes.c_void_p, ctypes.addressof(off))) < 0:
            return None
        return round(level.value * 100), bool(off.value)
    return _endpoint(0, read, None)


class WAVEINCAPS(ctypes.Structure):
    _fields_ = [("wMid", w.WORD), ("wPid", w.WORD), ("vDriverVersion", w.UINT), ("szPname", w.WCHAR * 32), ("dwFormats", w.DWORD), ("wChannels", w.WORD), ("wReserved1", w.WORD)]


CHOSEN = "microphone"  # the setting that holds the name of the one chosen in the main window; "" for the one Windows uses
SOUND_DEVICES = r"SOFTWARE\Microsoft\Windows\CurrentVersion\MMDevices\Audio\Capture"


def _devices(lib):
    """[(its number for waveIn, its name, its id in Windows), ...] of every microphone that's there now, the one Windows uses by itself first. Nothing is opened."""
    lib.waveInMessage.argtypes = [ctypes.c_size_t, ctypes.c_uint, ctypes.c_void_p, ctypes.c_size_t]
    usual, flags, found = w.DWORD(WAVE_MAPPER), w.DWORD(), []
    lib.waveInMessage(WAVE_MAPPER, 0x2015, ctypes.addressof(usual), ctypes.addressof(flags))  # DRVM_MAPPER_PREFERRED_GET
    for number in range(lib.waveInGetNumDevs()):
        about, size, ident = WAVEINCAPS(), w.ULONG(), ""
        if lib.waveInGetDevCapsW(ctypes.c_size_t(number), ctypes.byref(about), ctypes.sizeof(about)):
            continue
        if not lib.waveInMessage(number, 0x0812, ctypes.addressof(size), 0) and 2 < size.value < 1000:  # DRV_QUERYFUNCTIONINSTANCEIDSIZE, then the id itself
            text = ctypes.create_unicode_buffer(size.value // 2 + 1)
            if not lib.waveInMessage(number, 0x0811, ctypes.addressof(text), size.value):
                ident = text.value
        name = _whole_name(ident) or about.szPname.strip()
        same = sum(one == name or one.startswith(name + " (") and one[len(name) + 2:-1].isdigit() for _, one, _ in found)
        found.append((number, f"{name} ({same + 1})" if same else name, ident))
    return sorted(found, key=lambda one: one[0] != usual.value)


def _whole_name(ident):
    """A microphone's name as Windows' settings show it: waveIn cuts it off after 31 letters. "" when it isn't written down."""
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, SOUND_DEVICES + "\\" + ident.rpartition(".")[2] + r"\Properties", 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as about:
            kind, of = (str(winreg.QueryValueEx(about, value)[0]).strip() for value in ("{a45c254e-df1c-4efd-8020-67d146a850e0},2", "{b3f8fa53-0004-438e-9003-51a46e139bfc},6"))
        return f"{kind} ({of})" if kind and of else ""
    except OSError:
        return ""


def _chosen(lib):
    """(number, name, id) of the microphone chosen in the main window, or None: none was, it's not there now, or it's the one Windows uses anyway."""
    import answer_memory  # here, not at the top: only the choice is kept there
    try:
        name = answer_memory.setting(CHOSEN)
        return next((one for one in _devices(lib)[1:] if one[1] == name), None) if name else None
    except Exception:  # noqa: BLE001 - Windows' own one then: it's never deaf because of this
        return None


def choices():
    """For the main window: the names of the microphones, the chosen one ("" for whatever Windows uses), and which one Windows uses now."""
    import answer_memory
    names = [name for _, name, _ in _devices(_winmm())]
    return {"list": names, "chosen": answer_memory.setting(CHOSEN), "usual": names[0] if names else ""}


def choose(name):
    """Listens to this one from the next time voice mode is turned on."""
    import answer_memory
    if name and name not in choices()["list"]:
        raise ValueError("That microphone isn't there any more.")
    answer_memory.set_setting(CHOSEN, name)
    return choices()


def muted():
    """True when Windows has the microphone muted (its mute key, or Settings): it opens and sends only silence, so
    voice mode seemed to listen and heard nothing. Only looks, never changes it. False when Windows can't say."""
    def read(volume, call):
        # IAudioEndpointVolume: 14 is SetMute (never call it: one place off muted a real microphone), 15 is GetMute.
        answer = w.BOOL()
        return call(volume, 15, (ctypes.c_void_p, ctypes.addressof(answer))) >= 0 and bool(answer.value)
    chosen = _chosen(_winmm())
    return _endpoint(1, read, False, chosen[2] if chosen else "")


def _endpoint(flow, read, unknown, ident=""):
    """What read(its volume, call) says of Windows' own speaker (flow 0) or microphone (flow 1), or of the one with this id; unknown when there's none."""
    def call(thing, slot, *args):
        table = ctypes.cast(thing, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
        kinds = [kind for kind, _ in args]
        return ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *kinds)(table[slot])(thing, *[v for _, v in args])

    def name(text):
        return ctypes.create_string_buffer(uuid.UUID(text).bytes_le, 16)

    P, held, ole = ctypes.c_void_p, [], ctypes.WinDLL("ole32")
    ready = ole.CoInitializeEx(None, 0) >= 0
    try:
        finder, device, volume = P(), P(), P()
        if ole.CoCreateInstance(name("BCDE0395-E52F-467C-8E3D-C4579291692E"), None, 23,
                                name("A95664D2-9614-4F35-A746-DE8DB63617E6"), ctypes.byref(finder)) < 0:
            return unknown
        held.append(finder)
        if (call(finder, 5, (ctypes.c_wchar_p, ident), (P, ctypes.addressof(device))) if ident  # GetDevice
                else call(finder, 4, (ctypes.c_int, flow), (ctypes.c_int, 0), (P, ctypes.addressof(device)))) < 0:
            return unknown  # GetDefaultAudioEndpoint: no such device
        held.append(device)
        which = name("5CDF2C82-841E-4546-9722-0CF74078229A")
        if call(device, 3, (P, ctypes.addressof(which)), (w.DWORD, 23), (P, None), (P, ctypes.addressof(volume))) < 0:
            return unknown
        held.append(volume)
        return read(volume, call)
    except OSError:
        return unknown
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


def height(sound):
    """How high the sound bars of voice mode stand: 0.0 to 4.0, finer than loudness(). Every doubling of the sound adds the same, as an ear hears it."""
    samples = array.array("h", sound[:len(sound) // 2 * 2])
    top = max(max(samples), -min(samples)) if samples else 0
    return round(min(4.0, max(0.0, 0.7 * math.log2(max(top, 1) / 300))), 1)


HUM = 16  # of 4,000 a second: what changes slower than this many (4 ms) is lower than a voice
HUMS = 0.3  # how strong it is, against the rest, before the rest is looked at by itself
VOICE = 0.6  # pitch() of a voice: 86% of the pieces of all test voices had it; no breath, key, cough, door or fan did (0.52 at most)


def pitch(sound):
    """How much a piece of sound repeats itself the way a voice does: tone()'s first number."""
    return tone(sound)[0]


def tone(sound):
    """(how much, how many times a second). How much a piece of sound repeats itself the way a voice does, 70 to 400 times a second: 0 to 1. A breath, a key or a fan has no pitch,
    however loud it is. 0.6 ms for 100 ms of sound. Looked for in three overlapping parts, each side of a part held against its own loudness: in
    a short deep "stop" or "yes" the voice begins and ends within one piece, and they weren't heard. When no voice is found, once more without what's
    lower than one (0.6 ms more): a fan's hum covered it. Real: "send it", said twice to a card, and "exit full screen" weren't heard at all."""
    samples = array.array("h", sound[:len(sound) // 2 * 2])
    slow = [sum(samples[i:i + 4]) for i in range(0, len(samples) - 3, 4)]  # 4,000 a second is enough for a voice's pitch
    middle = sum(slow) / max(1, len(slow))
    found = repeats([value - middle for value in slow])
    if found[0] >= VOICE or len(slow) < 4 * HUM:
        return found
    added = list(itertools.accumulate(slow, initial=0))
    low = [(after - before) / HUM for after, before in zip(added[HUM:], added)]
    rest = list(map(operator.sub, slow[HUM // 2:], low))
    if sum((value - middle) ** 2 for value in low) < HUMS * sum(value * value for value in rest):
        return found  # no hum: a key press without its lowest part repeats itself a little
    return max(found, repeats(rest))


def repeats(slow):
    """tone() of these 4,000 numbers a second."""
    size, best, often = len(slow) // 4, 0.0, 0
    for part in (slow[:2 * size], slow[size:3 * size], slow[2 * size:]):
        power, dipped = [value * value for value in part], False
        before = after = sum(power)
        for lag in range(1, min(58, len(part) - 20)):
            before, after = before - power[-lag], after - power[lag - 1]
            if lag < 6 or before <= 0 or after <= 0:
                continue
            alike = sum(map(operator.mul, part, part[lag:])) / (before * after) ** 0.5
            dipped = dipped or alike < 0.25
            # Twice as long repeats itself just as well: only what does so clearly better is another height, not the same voice an octave lower.
            if dipped and lag >= 10 and alike > best:
                best, often = alike, often if often and alike < best + 0.1 and lag > 1.7 * RATE / 4 / often else RATE / 4 / lag
    return best, often


class Feed:
    """What the microphone hears, on its way to Gemini. Nothing is lost: sound from before the session is ready waits
    here (the mic used to open 1.3 s after the button, and the first words were gone), and a slow connection
    holds up this queue, never the microphone."""
    MOST = 300  # pieces (30 s): a connection further behind than this is as good as gone

    def __init__(self, on_level=None):
        self.waiting, self.on_level, self.level = queue.Queue(), on_level, 0.0
        self.pieces, self.lost, self.loudest, self.over = 0, 0, 0, False

    def __call__(self, sound):
        self.pieces += 1
        if self.waiting.qsize() >= self.MOST:
            self.lost += 1
        else:
            self.waiting.put(sound)
        self.loudest = max(self.loudest, loudness(sound))
        level = height(sound) if self.on_level else 0.0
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
    It goes by how loud the sound is against the room and against this user's own voice, and by its pitch, never by words. Loudness against
    the room alone took a breath, a key or a mouse click for the user: each held back every step for 4 s and cut off what Gemini was deciding."""
    FIRST, REST = 5, 5      # pieces of 100 ms: the quiet that ends the first piece, and the ones after it. 3 cut 16 of 43 pieces while the user was still talking
    LIVE = 3  # pieces of 100 ms between two looks at what's being said, for the words on the island
    PAUSE, OWN_WAIT = 2, 0.3  # this much quiet, and urPal's own listener gets what was said so far; seconds the end of a piece waits for its words at most
    STARTS = 2              # loud pieces of the last 3 that make speech: a single click or tap isn't
    VOICED = 2              # of the last pieces, how many need a voice's pitch
    SOFT, SUNG = 1.3, 3     # a voice's pitch counts from this many times the room (anything else from 3 times), and this many of them are speech by
                            # themselves: in a noisy room the softer words of a sentence were taken for its end, and whole sentences were left out. Real,
                            # next to a loud fan: "type in Claude" was 1.4 to 1.9 times the room; 25 s of that fan had not one piece with a voice's pitch
    CLEAR = 1.8             # a voice's pitch this many times louder than the room is as good as a loud sound: next to a fan, "play" had two of them, at 1.9 and
                            # 2.3 times the room, and was left out
    RIGHT_AFTER, MORE = 4.0, 2  # so soon after they spoke (s), this many are enough: the end of a sentence, said softer after a breath
    LATELY, STEADY = 15, 3.2  # the room is never quieter than the quietest of the last 1.5 s: it began at 60, so in a noisy room the first request had no
                            # end. At most this part of the loudest of them: a word held long, equally loud, isn't the room
    WHISPER = 10            # or this many loud ones in a row without it, so somebody who whispers is heard too
    BEFORE = 6              # pieces kept from before that, so the first word is whole
    LONGEST = 100           # 10 s without a pause: a video or a fan, not a person; it's ended so Gemini can answer
    HOLD = 1.8              # seconds the next piece waits for Gemini's answer to the last, at most, while it answers in about a second
    SPARE, SLOWEST = 0.7, 2.2  # it waits this much longer than the last answer took, and at most SLOWEST longer than HOLD. In a long chat answers
                            # came after 1.6 to 1.9 s: every next piece cut one off just before it came, and nothing was answered for 26 s
    WORDLESS = 0.8          # seconds without written words for what somebody clearly said, before a second listener is asked. They come after
                            # 0.25 s, 0.75 s at most, measured; in that same chat they didn't come at all for 16 of 40 pieces
    OVER = 1.6              # seconds of quiet that end a request: a breath in the middle of one is shorter
    AGAIN = 30              # seconds after which it's too late to say a piece to a new session: they've said it again themselves
    UNHEARD = 1.2           # seconds a piece without words holds back what Gemini does; its words come 0.3 s after it, measured
    QUIETEST = 60          # average loudness that's never speech
    FAINTEST, NORMAL = 25, 600  # with a quiet microphone it's this, until words of a normal loudness were understood: sentences that were 90 at their loudest
                            # lost most of their words, and at 60 nothing was heard at all
    HUSHED = 12             # pieces with a voice in them that were too soft even for that, in the last 10 s: the user is told that the microphone is too quiet
    SHARE = 40              # the user's own voice, from pieces that had words, is at most this many times louder than what still counts
    SOFTER = 3              # speech whose loudest piece is this many times softer than the user's voice may be a TV or somebody else in the room:
    LEFTOVER = 2.2          # while the PC plays, this many times is enough for that: what's left of a video's sound was 2.2 to 4.9 times softer than the user,
                            # and an ad's first words cut off "I clicked the video", which then came 2 s later. Their softest "pause it" was 2.0 times softer
    LATER = 50              # while a task is under way it waits for its end, or this many pieces, so it can't cut off a step; the user's voice goes at once
    ASIDE, CHATTER, ANSWER = 25, 30, 20  # until then it's listened to on the side, once it ends or after this many pieces: what's nothing for urPal never reaches Gemini.
                            # Talk that goes on after that is heard in longer parts: 15 of them in 100 s would use up the free requests. Once somebody
                            # listens to it, it waits this many pieces longer than LATER for the answer, which takes 1 to 3 s
    RISE = 1.3              # one phrase raises how loud the user is known to be this much at most: after one shout 19 of 34 normal requests counted as a TV
    BRIDGE = 3              # pieces of sound without a voice that still go on with a sentence: typing right after a request kept it open for 6 s
    BANG = 1.5              # the loudest piece of a sentence counts at most as this many times the second loudest: a bang in it isn't its loudness
    OWN = 6                 # pieces of 100 ms with a voice, after which it's known how high the user's own is
    FURTHER = 1.4           # speech this many times softer than the user's, and this much higher or lower, is somebody else in the room: a voice that gets
    HIGHER, LOWER = 1.12, 1.25  # softer gets lower, not higher. Real: the user was at 105 to 133 Hz in all of 40 sentences, the others in the room at 143 to
                            # 211 and about half as loud, and what they said became "Play the movie 'urPal'", "File Explorer" and "portfolio"
    AGREE = 1.2             # more than half of the heights in a sentence are within this much of its middle one, or it says nothing about how high their voice is.
                            # Real: "open YouTube" was 400, 400, 210, 137, 133, 400 and 129 Hz, overtones of a voice at 133. Taken for 210, the user counted as
                            # somebody else until they spoke up. In 67 sentences of theirs that had 62% to 100% within it; the two learned wrong had 14% and 50%
    BREATH = 10             # speech that begins within this many pieces after the end of the last one, about as loud and as high as that, is the same person going on:
                            # "Open", a breath, "Roblox". The second half was listened to on the side first, 1.7 s. In 32 minutes of recordings nobody else went on so
    FAR = 1.6               # with a video on, the user spoke at 137 instead of 121 Hz. The video's own voice, at 266 and three times as loud as them, was once
                            # taken for theirs, and after it six of their requests were refused as somebody else's
    BEGINS, GOES_ON = 1.7, 1.2  # while the PC plays, a piece needs this many times what's usually left of the PC's sound (echo_out.py) to begin somebody's
                            # speech, and to go on with it: in 28 made-up rooms a video was taken for the user 127 s instead of 306, and no request was lost
    DIP = 8                 # inside a sentence: what's this many times softer than its loudest piece is a pause, also with a TV on. Only that: for one version 1 s
                            # of sound 3 times softer was its end too, and in 26 minutes of real recordings it ended five requests, four of them in the middle
    TUNES, JUMP, ABOVE, UNDER = 5, 2.2, 1.25, 10  # music from another device: this many of the 2.5 s before they began had a pitch in them, and they're this many times
                            # louder. Then what's no louder than it was (and a bit) isn't them. Their own recordings with a ring tone, an alarm or a video
                            # mixed in at a quarter of their voice: requests went out 0.6 to 1.4 s after the last word, half of them, and now 0.4 to 0.5
    SURE = 2                # so many requests teach how the user sounds by their words alone; after that only what something was done about (learned)
    FIRSTS = 5              # the first requests with words: when most of them would count as a TV's, the loud one was a shout. After a shout as the very first
                            # one, the next ten normal requests were taken for a TV's

    def __init__(self, send, mark, on_start=None, busy=lambda: False, working=lambda: False):
        self.send, self.mark, self.on_start, self.busy = send, mark, on_start, busy
        self.working, self.later = working, False  # whether a task is under way; whether soft speech waits for its end
        self.playing = lambda: False  # whether the PC plays sound right now: what comes through of it can be louder than the user, and says nothing about them
        self.played, self.guess = False, True  # whether it did during this piece; whether to tell voices apart at all: not after a wrong guess
        self.on_later = None  # called with a number and the sound of soft speech that waits; heard_later(number, whether it's for urPal) is the answer
        self.chatter = False  # whether the last one was nothing for urPal, in this task
        self.side = [0, 0, None]  # that number, how many of the waiting pieces it was about (0: not asked), and the answer (None: not there yet)
        self.calls = False  # whether soft speech and other voices only count with "Hey Pal" in them, which on_later listens for on this PC: then they always wait, not only
                            # in a task. Real: the second listener's limit was used up, and everybody in the room and every video went to Gemini
        self.called = 0  # the number of the last one that had it
        self.alone = 0  # the number of the last one that nobody could listen to
        self.went_on = 0  # the number of the last one that was the rest of the one before it
        self.on_soft = None  # called before the end of a piece that's much softer than the user's voice
        self.joined = False  # what waited goes as one piece with what comes right after it: the user's words don't wait for the answer to a TV's
        self.room, self.recent, self.waiting = self.QUIETEST, collections.deque(maxlen=max(self.BEFORE, self.WHISPER)), collections.deque()
        self.speaking, self.first, self.quiet, self.gap, self.length = False, True, 99, 0, 0
        self.voice = self.top = self.level = 0  # how loud the user's voice is, once Gemini wrote down words of theirs; the loudest of this piece
        self.sung = self.sang = 0  # how many of this piece's 100 ms had a voice's pitch; and of the last whole one
        self.tones, self.mine = [], collections.deque(maxlen=60)  # how high the voice in this piece is, each 100 ms (Hz); and the user's own voice lately
        self.tops, self.unsung = [0, 0], 0  # its two loudest 100 ms with a voice; how many without one went by since the last with one
        self.hushed = collections.deque(maxlen=100)  # whether the last ones had a voice in them that was too soft
        self.lately = collections.deque(maxlen=self.LATELY)  # how loud the last ones were
        self.around, self.music, self.under = collections.deque(maxlen=25), 0, 0  # (how loud, whether with a pitch) of what isn't them; how loud the music is while
                            # they speak; how many in a row were no louder than that
        self.firsts = []    # how loud their first requests were
        self.usual, self.untaught = collections.deque(maxlen=7), None  # how loud their last ones were; the last piece with words, until something is done about it
        self.sounds, self.noisy = 0, False  # sounds that weren't speech, and whether there's one now
        self.story, self.worded = collections.deque(maxlen=40), 0  # [number, loudest, when it ended, seconds to its words, cut at LONGEST, its tones, whether the PC played]
        self.count = self.known = 0  # pieces so far, and how many of them Gemini has written down
        self.ended = 0     # when the last one ended
        self.started = 0   # when the last one began
        self.resting = self.broken = False  # broken: the session ended while it was listening
        self.meanwhile = None  # who gets the sound while no session listens (agents.Ears)
        self.missed = collections.deque(maxlen=60)  # 6 s: what's said while the next session opens
        self.said = collections.deque(maxlen=6)  # (number, sound) of the last pieces, for listening to them once more
        self.again = b""  # said just before the connection broke: the next session gets it first
        self.saying = []  # the piece being said now: all of it goes to the next session when this one ends in the middle
        self.deciding = 0  # when the last piece went to Gemini, until it has answered
        self.slow, self.replied = 0, 0  # seconds added to HOLD; the last piece Gemini began to answer
        self.expecting = lambda: False  # whether a card waits for an answer: one short, soft word is enough then, and it waits for nothing
        self.on_voice, self.told = None, False  # called once in each piece, as soon as it sounds like the user; whether it was
        self.ear, self.asked = None, None  # urPal's own listener (own_ear.py), and what it was asked about the piece being said now
        self.wrote = collections.OrderedDict()  # number: what it was asked about that piece, with its words once they're there
        self.on_own = None  # called with its words just before the end of a piece
        self.on_live = None  # called with its words while they're still speaking, a few times a second
        self.on_wordless = None  # called with the number and the sound of a piece that somebody said and that has no words yet

    def loud(self, sound):
        """Louder than the room: its level follows the quietest moments at once and noise that stays slowly."""
        samples = array.array("h", sound[:len(sound) // 2 * 2])
        level = sum(map(abs, samples)) // len(samples) if samples else 0
        least = max(self.QUIETEST if self.voice >= self.NORMAL else self.FAINTEST, self.voice / self.SHARE)
        self.level, is_loud, self.soft = level, level > max(least, 3 * self.room), level > max(least, self.SOFT * self.room)
        self.room = level if level < self.room else self.room * 1.01 + 1
        self.lately.append(level)
        if len(self.lately) == self.LATELY:
            self.room = max(self.room, min(min(self.lately), max(self.lately) / self.STEADY))
        return is_loud

    def rest(self):
        """The agents work and no session listens: the sound goes to `meanwhile`."""
        if not self.broken:
            self.missed.clear()
        self.resting = True

    def move(self):
        """Between two tasks, to a fresh session: the last moments go along, they may be the beginning of a word."""
        self.missed.clear()
        self.missed.extend([piece[0] for piece in self.recent][-self.BEFORE:])
        self.resting = True

    def resume(self, send, mark):
        """A new session listens, with nothing left over from before."""
        self.send, self.mark = send, mark
        begun = [self.again[at:at + RATE // 5] for at in range(0, len(self.again), RATE // 5)] + (self.saying + [piece[0] for piece in self.waiting] if self.broken else [])
        self.again = b""
        self.recent.clear()
        self.waiting.clear()
        self.speaking, self.first, self.quiet, self.gap, self.length = False, True, 99, 0, 0
        self.music = self.under = 0
        self.saying, self.broken, self.later, self.joined = [], False, False, False
        self.side = [self.side[0], 0, None]
        self.waiting.extend(self.weigh(sound) for sound in begun + list(self.missed))  # begun before it was ready
        self.known, self.deciding, self.resting = self.count, 0, False

    def __call__(self, sound):
        if self.resting:
            listener = self.meanwhile
            return listener(sound) if listener else self.missed.append(sound)
        try:
            self._hear(sound)
        except OSError:  # its session is gone. This ended the microphone's thread, so nothing was heard any more after a fresh one began
            if not self.resting:  # else: it was closed for the agents just now
                self.broken = self.resting = True
                self.missed.clear()

    def _hear(self, sound):
        self.waiting.append(self.weigh(sound))
        self.quiet = 0 if self.speaking else self.quiet + 1
        if self.deciding and not self.expecting() and (self.busy() or time.time() - self.deciding < self.HOLD + self.slow):
            return
        if self.deciding and self.replied < self.count and self.talking():
            self.slow = min(self.SLOWEST, self.slow + self.SPARE)  # its answer is cut off now: the next one gets longer
        self.deciding = 0
        while self.waiting and not self.deciding:
            waited, self.later = self.later, not self.speaking and self.softly()
            if waited and not self.later and self.calls:
                self.begin_with_them()
            if self.later:
                if not self.not_for_us():
                    return
                continue
            self.joined = self.joined or waited
            self._pass_on(*self.waiting.popleft())
        self.joined = self.joined and bool(self.waiting)
        if not self.speaking and not self.deciding and self.quiet >= self.REST:
            self.first = True  # what comes next is a new request

    def not_for_us(self):
        """Soft speech waits: it's listened to on the side, once. True when that was nothing for urPal, and it's gone."""
        number, many, wanted = self.side
        if many and wanted is False:
            for _ in range(min(many, len(self.waiting))):
                self.waiting.popleft()
            self.recent.clear()
            self.side, self.later, self.chatter = [number, 0, None], False, True
            return True
        ended = len(self.waiting) > self.REST and not any(piece[1] for piece in list(self.waiting)[-self.REST:])
        if self.on_later and not many and (len(self.waiting) >= self.CHATTER if self.chatter else ended or len(self.waiting) >= self.ASIDE):
            self.side = [number + 1, len(self.waiting), None]
            self.on_later(number + 1, b"".join(piece[0] for piece in [*self.recent, *self.waiting]))
        return False

    def begin_with_them(self):
        """The user speaks up while somebody soft is talking: what was said before that isn't theirs. Real: a video's words and "okay, pause" were one sentence."""
        if self.side[2] or self.called == self.count + 1 or self.alone == self.side[0] and self.side[1]:
            return
        own = self.voice / (self.LEFTOVER if self.playing() else self.SOFTER)
        waiting = list(self.waiting)
        first = next((n for n, piece in enumerate(waiting) if piece[3] >= own), self.last_pause(waiting))
        # Only up to a pause, and only what isn't as high as their voice: it may be their own sentence, begun softly. Real: "Can", a breath, "you pause it".
        pause = next((n for n in range(first, self.PAUSE, -1) if not any(piece[1] for piece in waiting[n - self.PAUSE:n])), 0)
        cut, own = max(0, min(pause, first - self.BEFORE)), sorted(self.mine)[len(self.mine) // 2] if len(self.mine) >= self.OWN else 0
        tones = sorted(piece[2] for piece in waiting[:cut] if piece[2])
        if not own or tones and own / self.LOWER < tones[len(tones) // 2] < own * self.HIGHER:
            return
        for _ in range(cut):
            self.waiting.popleft()
            self.recent.clear()

    def heard_later(self, number, wanted):
        """The answer to on_later, from another thread. One that comes too late, when the piece went to Gemini already, changes nothing."""
        side = self.side
        if side[0] == number and side[1]:  # nothing waits for it any more: it said "for urPal" of the next talk in the room, and that interrupted the task
            side[2] = wanted
            self.called = number if wanted and self.calls else self.called

    def nobody_listens(self, number):
        """No answer will come: a used-up limit, no internet, or too many sounds in a minute. What waits goes to Gemini after LATER, as if nobody had been asked."""
        if self.side[0] == number:
            self.alone = number

    def softly(self):
        """Whether what begins now is speech much softer than the user's, in the middle of a task."""
        if not (self.voice and not self.side[2] and len(self.waiting) < self.LATER + (self.ANSWER if self.side[1] and self.alone != self.side[0] else 0) and self.speech([*self.recent, self.waiting[0]]) and (self.calls or self.working()) and not self.expecting()):
            return False
        heard = [*self.recent, *self.waiting]
        top, tones = max(piece[3] for piece in heard), [piece[2] for piece in heard if piece[2]]
        if self.playing() and not self.working() and top * self.LEFTOVER >= self.voice:
            return False  # loud enough to be them, and over a video they speak higher: "you can skip that" was
        if not self.not_theirs(top, tones, self.MORE) or self.goes_on(heard, top, tones):
            return False
        if self.calls and (since := self.last_pause(heard)):  # somebody far away, a pause, and then the user: together they counted as the other one
            top, tones = max(piece[3] for piece in heard[since:]), [piece[2] for piece in heard[since:] if piece[2]]
            return len(tones) < self.SUNG or self.not_theirs(top, tones, self.SUNG)
        return True

    def last_pause(self, pieces):
        """Where the last stretch of speech in these begins, after a pause; 0 when there was none."""
        spoke = next((n for n in range(len(pieces), 0, -1) if pieces[n - 1][1]), 0)
        return next((n for n in range(spoke - 1, self.PAUSE - 1, -1) if not any(piece[1] for piece in pieces[n - self.PAUSE:n])), 0)

    def goes_on(self, heard, top, tones):
        """Whether it's the rest of the last piece, after a breath: Gemini got the first half, so it gets this one too. Once, or a TV that got one sentence in would
        get all the others in; and not while the PC plays, what's left of a video goes on like that as well."""
        if not self.story or self.playing() or self.went_on == self.count or top * self.FURTHER < self.story[-1][1] or not (tones and self.story[-1][5]):
            return False
        since = self.quiet - len(heard) + next(n for n, piece in enumerate(heard) if piece[2])
        own, this = sorted(self.story[-1][5])[len(self.story[-1][5]) // 2], sorted(tones)[len(tones) // 2]
        if since > self.BREATH or not own / self.LOWER < this < own * self.LOWER:
            return False
        self.went_on = self.count + 1
        return True

    def not_theirs(self, top, tones, least):
        """Whether speech this loud and this high is most likely not the user's: much softer than theirs, or softer and another voice."""
        return top * (self.LEFTOVER if self.playing() else self.SOFTER) < self.voice or self.stranger(top, tones, least, self.playing())

    def stranger(self, top, tones, least=0, played=False):
        """Whether it's somebody else's voice: softer than the user's, and higher or lower than theirs ever is. While the PC plays, however loud, but then
        only what's far from theirs: over a video people speak up, and higher."""
        if not self.guess or len(self.mine) < self.OWN or len(tones) < (least or self.SUNG):
            return False
        own, this = sorted(self.mine)[len(self.mine) // 2], sorted(tones)[len(tones) // 2]
        return played and not own / self.FAR < this < own * self.FAR or top * self.FURTHER < self.voice and not own / self.LOWER < this < own * self.HIGHER

    def others(self, number):
        """Whether all that was said from this piece on was said by somebody else in the room."""
        if self.called >= number:
            return False
        said = [piece for piece in list(self.story) if piece[0] >= number and (len(piece[5]) >= self.SUNG or piece[1] * self.SOFTER >= self.voice)]  # no noises
        return bool(said) and all(self.stranger(piece[1], piece[5], 0, piece[6]) for piece in said)

    def theirs(self):
        """Whether the last piece was surely the user: about as loud as they are, and as high. A sound without any words written down counts then: their "pause it"
        was written down as "urPal", as noises are, and what Gemini had rightly understood by ear wasn't done."""
        if not self.story or not self.guess or len(self.mine) < self.OWN or len(self.story[-1][5]) < self.SUNG:
            return False
        own, this = sorted(self.mine)[len(self.mine) // 2], sorted(self.story[-1][5])[len(self.story[-1][5]) // 2]
        return own / self.LOWER < this < own * self.LOWER and self.story[-1][1] * (self.FURTHER if self.story[-1][6] else self.LEFTOVER) >= self.voice

    def mine_after_all(self):
        """They said that it was them: what was known about their voice is dropped, and voice mode doesn't guess again until it's opened anew."""
        self.mine.clear()
        self.guess = False
        self.voice = self.story[-1][1] if self.story else 0

    def weigh(self, sound):
        """(the sound, whether it's loud: 2, or a soft voice: 1, how high the voice in it is, 0 without one, how loud)."""
        room = self.room
        loud = self.loud(sound)
        if getattr(sound, "more", 99) <= (self.GOES_ON if self.speaking else self.BEGINS):
            return sound, 0, 0, self.level  # only what's left of the PC's own sound
        much, often = tone(sound) if loud or self.soft else (0, 0)
        voiced = often if much >= VOICE else 0
        self.hushed.append(not self.voice and 4 < self.level <= self.FAINTEST and self.level > 2 * self.room and pitch(sound) >= VOICE)
        return sound, 2 if loud or voiced and self.level > self.CLEAR * room else int(voiced > 0), voiced, self.level

    def speech(self, pieces):
        """Whether these last pieces are somebody speaking."""
        loud = [was for _, was, _, _ in pieces]
        if sum(was > 0 for was in loud[-3:]) < self.STARTS:
            return False
        sung = sum(voiced > 0 for _, _, voiced, _ in pieces[-self.BEFORE:])
        few = time.time() - self.ended < self.RIGHT_AFTER or sung == self.MORE and self.expecting()
        return sung >= (self.MORE if few else self.SUNG) or sum(was > 1 for was in loud[-self.BEFORE:]) >= self.STARTS and (
            sung >= self.VOICED or sum(was > 1 for was in loud[-self.WHISPER:]) >= self.WHISPER)

    def beside(self, level, voiced):
        """Learns how loud the music in the room is, from what sounded just before they began: a steady sound with a pitch, and then something much louder."""
        if self.music and level > self.music * self.ABOVE:
            return
        before = list(self.around)[:-self.STARTS - 1]  # the last ones may be their first word already
        if not self.music and len(before) >= self.LATELY:
            most = sorted(was for was, _ in before)[-3]
            if level > self.JUMP * most and sum(sung for _, sung in before) >= self.TUNES and sum(was * 3 > most for was, _ in before) * 5 >= 3 * len(before):
                self.music = most
                return
        self.around.append((level, voiced > 0))

    def _pass_on(self, sound, loud, voiced, level):
        self.beside(level, voiced)
        if not self.speaking:
            self.recent.append((sound, loud, voiced, level))
            if not self.speech(list(self.recent)):
                last = [was for _, was, _, _ in self.recent][-3:]
                self.noisy, was = sum(level > 0 for level in last) >= self.STARTS or self.noisy and any(last), self.noisy
                self.sounds += was and not self.noisy
                return
            self.speaking, self.noisy, self.gap, self.length, self.under = True, False, 0, 0, 0
            self.tops, self.unsung = ([0, 0] + sorted(was for _, _, sung, was in self.recent if sung))[-2:], 0
            self.top = self.height() or max(was for _, _, _, was in self.recent)
            self.asked = None
            self.tones, self.played = [sung for _, _, sung, _ in self.recent if sung], self.playing()
            self.sung = len(self.tones)  # what made it speech counts too. Real: "open YouTube" has six of them, four were counted, and for "pause it" one of three:
                                         # nobody was asked for the words of a request that short. In 24 minutes that was so for 47 of 192, and 45 had words in them
            self.count += 1
            self.started = time.time()  # when they began to say it
            self.side, self.chatter = [self.side[0], 0, None], False
            self.mark("activityStart")
            self.told = False
            self.tell()
            if self.on_start:
                self.on_start()
            begins = next((n for n, piece in enumerate(self.recent) if piece[1]), 0)  # soft words are sure to be speech only later: from their first sound on
            self.saying = [piece[0] for piece in list(self.recent)[-max(self.BEFORE if voiced else self.WHISPER, len(self.recent) - begins + 2):]]
            self.recent.clear()
            for earlier in self.saying:
                self.send(earlier)
            return
        self.saying.append(sound)
        self.send(sound)
        self.played = self.played or self.playing()
        self.unsung = 0 if voiced else self.unsung + 1
        self.tops = sorted([*self.tops, level])[-2:] if voiced else self.tops
        self.tones += [voiced] if voiced else []
        self.top = self.height() or max(self.top, level)
        self.tell()
        goes_on = loud and level * self.DIP > self.top and (self.unsung <= self.BRIDGE or not self.tops[1])  # somebody who whispers has no pitch at all
        self.gap, self.length, self.sung = 0 if goes_on else self.gap + 1, self.length + 1, self.sung + (voiced > 0)
        self.under = self.under + 1 if level <= self.music * self.ABOVE else 0
        if self.ear and (not self.gap or self.gap == self.PAUSE):  # at the first quiet moment, so that its words are there when the piece ends and nothing waits for them
            self.asked = self.ear.ask(b"".join(self.saying)) if self.gap else None
        if self.ear and self.on_live and self.told and not self.gap and self.length % self.LIVE == 0 and self.ear.free():
            number = self.count
            self.ear.ask(b"".join(self.saying), lambda words: self.count == number and self.speaking and self.on_live(words))
        if self.length >= self.LONGEST and (self.sung < self.LONGEST / 5 or self.story and self.story[-1][3] is None and self.story[-1][4]):
            self.room = max(self.room, level / 2)  # 10 s and hardly any voice in it, or a second one this long and no words in the first: the room is this loud
        if self.gap >= (self.FIRST if self.first else self.REST) and not (self.joined and self.waiting) or self.length >= self.LONGEST \
                or self.under >= self.UNDER and not (self.joined and self.waiting):
            self.speaking, self.first, self.deciding, self.music = False, False, time.time(), 0
            self.ended, self.sang = self.deciding, self.sung
            self.story.append([self.count, int(self.top), self.ended, None, self.length >= self.LONGEST, self.tones, self.played])
            self.said.append((self.count, b"".join(self.saying)))
            if self.on_soft and self.faint():
                self.on_soft()
            if self.ear and self.sung >= self.SUNG:
                asked = self.wrote[self.count] = self.asked or self.ear.ask(b"".join(self.saying))
                while len(self.wrote) > 40:
                    self.wrote.popitem(last=False)
                if asked.done.wait(self.OWN_WAIT) and asked.words and self.on_own and not self.faint():
                    self.on_own(asked.words)
            self.mark("activityEnd")
            if self.on_wordless and self.sung >= self.SUNG and not self.faint():
                late = threading.Timer(self.patience(), self.wordless, (self.count, b"".join(self.saying)))
                late.daemon = True
                late.start()
            self.saying = []

    def tell(self):
        """The user speaks: known long before their words are written down. Not for a voice that's most likely a video's or somebody else's."""
        if self.on_voice and not self.told and (len(self.tones) >= self.SUNG or not self.mine) and not self.not_theirs(self.top, self.tones, 0):
            self.told = True
            self.on_voice()

    def height(self):
        """How loud the voice in this piece is at its loudest; 0 when there's none in it."""
        return min(self.tops[1], self.BANG * self.tops[0]) if self.tops[0] else self.tops[1]

    def too_quiet(self):
        """Somebody speaks, and the microphone is so quiet that none of it can be used."""
        return sum(self.hushed) >= self.HUSHED

    def new_microphone(self):
        """Another microphone hears the same voice louder or softer: what was known about it is from the last one."""
        self.voice, self.room, self.music = 0, self.QUIETEST, 0
        for known in (self.lately, self.around, self.firsts):
            known.clear()

    def patience(self):
        """Seconds the words of a piece get to come by themselves: on a slow connection they're all a bit late, and the second listener was asked for nothing."""
        lately = sorted([piece[3] for piece in list(self.story) if piece[3] is not None][-5:])
        return min(self.WORDLESS * 2, max(self.WORDLESS, lately[len(lately) // 2] + 0.4)) if lately else self.WORDLESS

    def unanswered(self):
        """The sound of what somebody said last, when Gemini neither wrote it down nor began to answer it: with the connection gone, it's said to the next session."""
        since = max(self.known, self.replied)
        return self.sound_from(since + 1, 10) if self.count > since and self.sang >= self.SUNG and not self.faint() and time.time() - self.ended < self.AGAIN else b""

    def wordless(self, number, sound):
        """A moment after a piece: nobody wrote down what was said in it."""
        if self.known < number and not self.resting:
            self.on_wordless(number, sound)

    def sound_from(self, number, most=20):
        """The sound of the pieces from this one on, at most the last `most` seconds."""
        return b"".join(sound for one, sound in list(self.said) if one >= number)[-most * RATE * 2:]

    def own_words(self, number):
        """What urPal's own listener wrote down for this piece, "" when there's nothing (yet)."""
        return self.wrote[number].words if number in self.wrote else ""

    def with_video(self, number):
        """Whether the PC played something during this piece. Real: over a video "Pause." was "Plus..." for urPal's own listener, and the session's right word wasn't taken."""
        return any(piece[0] == number and piece[6] for piece in list(self.story))

    def forget(self):
        """The last piece was an answer to a card and didn't go to Gemini: nothing waits for its words, and no step is judged by it."""
        self.wrote.pop(self.count, None)
        self.count, self.deciding = self.count - 1, 0
        self.story.pop()
        self.said.pop()
        self.ended = self.story[-1][2] if self.story else 0
        self.sung = self.sang = 0  # or a second listener is asked for its words

    def went(self, sound):
        """A piece that was held back went to Gemini after all."""
        self.count, self.ended = self.count + 1, time.time()
        self.deciding = self.ended
        self.story.append([self.count, int(self.top), self.ended, None, False, self.tones, self.played])
        self.said.append((self.count, sound))

    def talking(self):
        """The user is speaking now, or has said something Gemini hasn't been given yet."""
        waiting = list(self.waiting)
        return self.speaking or not self.later and any(self.speech(waiting[max(0, n - self.WHISPER):n]) for n in range(2, len(waiting) + 1))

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
        return bool(self.deciding) and time.time() - self.deciding < self.HOLD + (self.slow if self.replied < self.count else 0)

    def words_came(self):
        """Gemini wrote down what it heard. While a piece is still being said, those are the words of the one before. How loud that one was is
        how loud this user speaks; a softer one (a TV, somebody further away) brings that down only a little at a time. Only the last piece: one
        before it that nobody wrote down was no words. Real: a breath before the first request, 186 loud, was taken for how loud the user speaks
        (1,191), and for a minute everybody else in the room counted as the user. Nothing said while the PC plays teaches anything: it may be the PC."""
        self.known = max(self.known, self.count - bool(self.speaking))
        for piece in [one for one in self.story if one[0] <= self.known][-1:]:
            if piece[3] is None:
                piece[3], self.worded = time.time() - piece[2], self.worded + 1
                if self.calls and len(self.firsts) >= self.SURE:
                    self.untaught = piece  # words alone don't say that it was them: what's done about it does
                    continue
                self.learn(piece)

    def learned(self):
        """Something was done about the last piece, so the user said it. Real: others in the room talked for a minute, and it took them for the user: half as loud as before, and higher."""
        piece, self.untaught = self.untaught, None
        if piece:
            self.learn(piece)

    def learn(self, piece):
        if piece[6] or self.stranger(piece[1], piece[5]):
            return
        middle = sorted(piece[5])[len(piece[5]) // 2] if piece[5] else 0
        if not piece[1] * self.SOFTER < self.voice and sum(middle / self.AGREE < was < middle * self.AGREE for was in piece[5]) * 2 > len(piece[5]):
            self.mine.extend(piece[5])
        self.voice = max(min(piece[1], self.voice * self.RISE) if self.voice else piece[1], self.voice * (0.95 if piece[1] * self.SOFTER < self.voice else 0.8))
        if len(self.firsts) < self.FIRSTS:
            self.firsts.append(piece[1])
            usual = sorted(self.firsts)[len(self.firsts) // 2]
            self.voice = usual if len(self.firsts) > 2 and usual * self.SOFTER < self.voice else self.voice
        self.usual.append(piece[1])
        if self.calls and len(self.usual) > 2:  # one loud "stop!" no longer makes the next, quieter words somebody else's
            self.voice = sorted(self.usual)[len(self.usual) * 2 // 3]

    def wordy(self):
        """Whether Gemini wrote down words for the last piece."""
        return self.known >= self.count and bool(self.story) and self.story[-1][3] is not None

    def clearly(self, least):
        """Whether the last piece was somebody speaking as loud as the user, with this many of its 100 ms having a voice: no knock, no TV. Before their first
        words were written down nobody knows how loud they are: a song on a phone was "clearly spoken" then, and what Gemini made of it was done."""
        return self.voice > 0 and self.sang >= least and not self.faint()

    def faint(self):
        """Whether the last piece was much softer than the user's voice, or another one: a TV or somebody else, most likely."""
        return self.called != self.count and (self.softer() or bool(self.story) and self.stranger(self.story[-1][1], self.story[-1][5], self.SUNG, self.story[-1][6]))

    def softer(self):
        """Whether the last piece was much softer than the user's voice."""
        return bool(self.story) and self.story[-1][1] * self.SOFTER < self.voice

    def summary(self):
        """For the log: what voice mode took for speech and what not, in numbers only."""
        took = [piece[3] for piece in self.story if piece[3] is not None]
        return (f"{self.count} pieces of speech, {self.count - bool(self.speaking) - self.worded} without words; {self.sounds} other sounds left out; "
                f"room {self.room:.0f}, voice {self.voice:.0f}" + (f"; words after {sum(took) / len(took):.1f} s, {max(took):.1f} s at most" if took else ""))

    def unheard(self):
        """Gemini hasn't written down the last piece yet, so whatever it does now was decided without it. Not for
        longer than UNHEARD: a noise has no words."""
        return self.known < self.count and time.time() - self.ended < self.UNHEARD

    def answering(self):
        """Gemini begins to answer the last piece: how long that took is how long the next one gets."""
        if self.deciding and self.replied < self.count and not self.speaking:
            self.replied = self.count
            self.slow = min(self.SLOWEST, max(0, time.time() - self.ended + self.SPARE - self.HOLD))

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
            self.deciding = time.time() - self.HOLD / 2 - self.slow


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


class Heard(bytes):
    """A piece of sound from urPal's own echo filter, and how much more it is than what's usually left of the PC's sound (99: nothing plays)."""
    more, took = 99.0, 0.0  # and the seconds the filter needed


class EchoOut:
    """urPal's own echo filter (echo_out.py), in a Python of its own that ends with this one. Each piece given to it comes back
    without the PC's sound: on_clean(piece, whether the PC's sound was found in it, the piece as it was)."""
    PROGRAM = [sys.executable, str(Path(__file__).with_name("echo_out.py"))]
    LATE = 0.6  # seconds a piece may take (it's 8 ms): then the filter hangs, and what waits goes on as it was
    HEAD = struct.Struct("<fi")
    NEEDS = Path(__file__).with_name("lib") / "numpy"

    def __init__(self, on_clean):
        if not self.NEEDS.exists():
            raise OSError("numpy isn't in backend/lib: urPal runs from its source")
        self.on_clean, self.given, self.waiting, self.ready, self.lock = on_clean, queue.SimpleQueue(), collections.deque(), False, threading.Lock()
        self.process = subprocess.Popen(self.PROGRAM, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        for work in (self._write, self._read):
            threading.Thread(target=work, daemon=True).start()

    def give(self, sound):
        """Whether it takes this piece. Before it's ready (0.4 s) and after it broke it takes none."""
        with self.lock:
            if not self.ready or len(sound) != PIECE:
                return False
            self.waiting.append((time.time(), sound))
        self.given.put(sound)
        return True

    def broken(self):
        with self.lock:
            return self.process.poll() is not None or bool(self.waiting) and time.time() - self.waiting[0][0] > self.LATE

    def _write(self):
        """On its own thread: a program that hangs never holds up the microphone."""
        try:
            while sound := self.given.get():
                self.process.stdin.write(sound)
                self.process.stdin.flush()
            self.process.stdin.close()
        except (OSError, ValueError):
            pass

    def _read(self):
        out = self.process.stdout
        self.ready = len(out.read(self.HEAD.size)) == self.HEAD.size
        while len(head := out.read(self.HEAD.size)) == self.HEAD.size and len(sound := out.read(PIECE)) == PIECE:
            with self.lock:
                if not self.waiting:
                    return  # it was given up
                given, was = self.waiting.popleft()
            clean = Heard(sound)
            clean.more, found = self.HEAD.unpack(head)
            clean.took = time.time() - given
            self.on_clean(clean, bool(found), was)
        out.close()

    def stop(self):
        """Ends it. Gives back the pieces that never came back."""
        with self.lock:
            left, self.ready = [sound for _, sound in self.waiting], False
            self.waiting.clear()
        self.given.put(b"")
        try:
            self.process.kill()
        except OSError:
            pass
        return left


class WithoutThePC:
    """The microphone without the PC's own sound: urPal took a YouTube video's words for the user's. urPal's own filter (EchoOut) takes it out.
    While that hasn't found the PC's sound in the microphone, or doesn't run, it's as it was before: while the PC plays something, what Windows' echo
    filter (clean_mic.py) gives goes on in place of the plain microphone; else the plain one, as always, because Windows' filter gives nothing
    while the speakers are quiet. Without any filter: the plain one."""
    GAP = 0.6  # seconds Windows' filter may give nothing while the PC plays, before the plain microphone takes over: never deaf
    TRIES = 5  # starts that fail in a row before it's taken as a PC without the filter
    SILENT = 20  # pieces without any sound of the PC, after which the microphone goes on as it is: the filter gives everything 0.03 s later
    silent = 0  # how many it were in a row
    own, found, starts = None, False, 0  # urPal's own filter; whether it takes the PC's sound out now; how many times it was started
    failed, taken, took = None, 0, 0.0  # why a filter didn't start; pieces the PC's sound was taken out of, and the seconds that took

    def __init__(self, on_sound, windows=True):
        """windows: whether Windows' filter is used too. It listens to the microphone that Windows uses, so not when another one was chosen."""
        self.on_sound, self.over, self.playing, self.heard = on_sound, threading.Event(), False, 0
        self.thread = threading.Thread(target=self._read if windows else lambda: None, daemon=True)
        self.thread.start()
        threading.Thread(target=self.fresh, daemon=True).start()

    def fresh(self):
        """Starts urPal's own filter, again after it broke or with another microphone."""
        left, self.own, self.found = self.own.stop() if self.own else [], None, False
        for sound in left:
            self._as_before(sound)
        if self.starts < self.TRIES and not self.over.is_set():
            self.starts += 1
            try:
                self.own = EchoOut(self._cleaned)
            except OSError as error:  # kept from starting
                self.starts, self.failed = self.TRIES, error
            if self.own and self.over.is_set():
                self.own.stop()

    def plain(self, sound):
        """What the microphone heard."""
        if self.own and self.own.broken():
            self.fresh()
        if not (self.own and self.own.give(sound)):
            self._as_before(sound)

    def _cleaned(self, sound, found, was):
        self.found, self.taken, self.took = found, self.taken + found, self.took + (sound.took if found else 0)
        self.silent = self.silent + 1 if not found and getattr(sound, "more", 0) >= 99 else 0
        if not self.thread.is_alive():
            self.playing = found  # nothing else says so on a PC without Windows' filter
        try:
            if self.playing and not found:
                self._as_before(was)
            else:
                self.on_sound(was if self.silent > self.SILENT else sound)
        except OSError:  # the Live session is gone
            self.over.set()

    def summary(self):
        """For the log, in numbers only."""
        if not (self.own and self.own.ready):
            return f"urPal's own echo filter didn't run ({self.failed or 'it ended ' + str(self.starts) + ' times'})"
        return f"the PC's sound taken out of {self.taken} pieces" + (f", {self.took / self.taken * 1000:.0f} ms each" if self.taken else "")

    def _as_before(self, sound):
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
                        if self.playing and not self.found:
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
        if self.own:
            self.own.stop()
        self.thread.join(1)


class Mic:
    """Calls on_sound(bytes) with each 100 ms of sound from the microphone until stop(): the one chosen in the main window while it's there, else the one Windows uses."""
    GONE = 2.5  # seconds without a piece: the microphone was unplugged, or Windows moved to another one

    def __init__(self, on_sound):
        self.on_sound = on_sound
        self.over = threading.Event()
        self.thread = self.without_pc = None
        self.again = 0  # how many times it was opened again
        self.nothing = 0  # pieces in a row without any sound at all: a microphone that works always hears a little

    def start(self):
        """Opens the microphone. OSError if there's none, or Windows' privacy settings keep apps from it."""
        self.lib = _winmm()
        self._open()
        self.without_pc = WithoutThePC(self.on_sound, windows=not self.chosen)
        self.thread = threading.Thread(target=self._read, daemon=True)
        self.thread.start()

    def _open(self):
        fmt = WAVEFORMATEX(WAVE_FORMAT_PCM, 1, RATE, RATE * 2, 2, 16, 0)
        self.handle, self.chosen = ctypes.c_void_p(), _chosen(self.lib)
        failed = self.lib.waveInOpen(ctypes.byref(self.handle), self.chosen[0] if self.chosen else WAVE_MAPPER, ctypes.byref(fmt), 0, 0, 0)
        if failed and self.chosen:  # another program has it to itself, or it was pulled out just now
            self.chosen = None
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

    def _shut(self):
        self.lib.waveInReset(self.handle)
        size = ctypes.sizeof(WAVEHDR)
        for header in self.headers:
            self.lib.waveInUnprepareHeader(self.handle, ctypes.byref(header), size)
        self.lib.waveInClose(self.handle)

    def _read(self):
        size, at, last = ctypes.sizeof(WAVEHDR), 0, time.time()
        while not self.over.is_set():
            header = self.headers[at]
            if not header.dwFlags & WHDR_DONE:
                if time.time() - last > self.GONE:  # a headset pulled out: voice mode went on "listening" to nothing
                    last, at, self.again = time.time(), 0, self.again + 1
                    try:
                        self._shut()
                        self._open()
                        self.without_pc.starts = 0
                        self.without_pc.fresh()  # what it learned is of the other one
                    except OSError:
                        pass  # none now: tried again in a moment
                self.over.wait(0.02)
                continue
            last = time.time()
            sound = ctypes.string_at(self.memory[at], header.dwBytesRecorded)
            header.dwFlags &= ~WHDR_DONE
            if not self.over.is_set():
                self.lib.waveInAddBuffer(self.handle, ctypes.byref(header), size)
            at = (at + 1) % BUFFERS
            self.nothing = 0 if any(sound) else self.nothing + 1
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
        self._shut()
        self.thread = None
