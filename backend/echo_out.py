"""What the microphone hears without what the PC itself plays: a video's words were taken for the user's, and Windows' own echo filter
(clean_mic.py) damages the user's voice under a loud video: of 11 requests over a video 2 were still right after it, about 9 after this one.
It knows nothing about voices. It gets the PC's sound straight from Windows, learns how that reaches the microphone (the speakers, the room, the
delay, two clocks that don't run alike), and takes it out. Nothing is saved or sent anywhere: the PC's sound stays in this program's memory, for
16 seconds at most.

mic.EchoOut starts it as a program of its own with voice mode, and it ends with it (its input closes). In: the microphone, 16 kHz mono 16-bit.
Out, first HEAD to say that it's ready, then for every 100 ms: how much more there is than what's usually left of the PC's sound (about 1 is only
a rest of the video, a voice is far more, 99 with nothing playing), whether the PC's sound was found in the microphone, and the sound.
It needs numpy, which the app has in backend/lib. A program of our own in C# was twice as fast, but a virus scanner took it for a virus."""
import ctypes
import ctypes.wintypes as w
import struct
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE / "lib")]  # the app's own Python doesn't look next to the file it runs
import numpy as np  # noqa: E402

from clean_mic import GUID, call  # noqa: E402
from mic import WAVE_FORMAT_PCM, WAVEFORMATEX  # noqa: E402

RATE, PIECE = 16000, 1600                       # samples a second, and in 100 ms
HEAD = struct.Struct("<fi")
N, H, F = 512, 128, 257                         # 32 ms at a time, every 8 ms, in 257 frequencies
WINDOW = np.sqrt(0.5 - 0.5 * np.cos(2 * np.pi * np.arange(N) / N))
BANDS = np.array([2, 4, 6, 8, 10, 12, 14, 16, 18, 20, 23, 27, 32, 37, 43, 50, 59, 68, 80, 93, 108, 126, 147, 172, 200])  # of 31 Hz


class Kept:
    """The last 8 to 16 seconds of a sound, by the number of the sample. What isn't there is silence."""
    SIZE = 1 << 18

    def __init__(self):
        self.all, self.first, self.end = np.zeros(self.SIZE), 0, 0

    def add(self, sound):
        for at in range(0, len(sound), self.SIZE // 2):
            part = sound[at:at + self.SIZE // 2]
            if self.end - self.first + len(part) > self.SIZE:
                stays = self.SIZE // 2
                self.all[:stays] = self.all[self.end - self.first - stays:self.end - self.first].copy()
                self.first = self.end - stays
            self.all[self.end - self.first:self.end - self.first + len(part)] = part
            self.end += len(part)

    def get(self, start, size):
        begin, stop = max(start, self.first), min(start + size, self.end)
        if begin == start and stop == start + size:
            return self.all[start - self.first:stop - self.first]
        out = np.zeros(size)
        if stop > begin:
            out[begin - start:stop - start] = self.all[begin - self.first:stop - self.first]
        return out


class Filter:
    """For every frequency the PC's sound of the last 128 ms, each part as loud and as late as it reaches the microphone. What it subtracts is learned
    with recursive least squares, weighted so that the user's voice, louder than what's left, teaches it nothing."""
    TAPS = 16                    # of 8 ms: how long the room rings
    KEEP = 0.998                 # how fast it forgets: about 4 s
    LOOK, EVERY = 32768, 8000    # samples looked at for the delay (2 s), and how often (0.5 s)
    EARLY, LATE = 4800, 11200    # where it's looked for: 300 ms before to 700 ms after the PC's sound (Bluetooth speakers are late)
    CLEAR = 12                   # how much the delay has to stand out, or the PC's sound isn't in the microphone (headphones)
    AHEAD = 160                  # the PC's sound is taken 10 ms too early, so nothing of it comes before what the filter sees
    WAIT = 4800                  # the user's voice never waits longer than this (0.3 s) for the PC's sound
    POINTS = 16                  # of the delay, for how differently the two clocks run (USB, Bluetooth): it breaks the filter in seconds
    UP, HIGH, TAIL = 0.004, 0.65, 0.8  # what's usually left of the PC's sound: 65% of the time less than this

    def __init__(self, pc):
        self.pc, self.mic, self.pc_start = pc, Kept(), 0  # pc(start, size); which of the PC's samples belongs to the microphone's first
        self.at = self.looked = self.since = self.counted = self.frames = 0
        self.shift, self.slope, self.learned = None, 0.0, 0.0
        self.heard, self.quickest, self.seen, self.together = -RATE, 1 << 60, [], None
        self.usual, self.hang, self.more, self.rest = np.ones(24), np.zeros(24), 0.0, 0.0
        self.sum, self.ready = np.zeros(N), [np.zeros(N - H // 2)]  # the first piece begins with this much silence (28 ms), so every piece in is one piece out at once
        self.waiting, self.found = N - H // 2, []
        self.restart()

    def restart(self):
        self.gains, self.played = np.zeros((F, self.TAPS), complex), np.zeros((F, self.TAPS), complex)  # (conjugated) and the PC's sound lately
        self.left, self.before, self.after = np.full(F, 1e4), 0.0, 0.0
        self.trust()

    def trust(self):
        """What comes now counts for more than what it has learned."""
        self.spread = np.tile(np.eye(self.TAPS, dtype=complex) * 1e-3, (F, 1, 1))
        self.outer = np.empty_like(self.spread)

    def keep_together(self, now):
        """Pieces the microphone lost (the PC was busy or slept) and hours of two clocks take the two apart. A piece can't come before it was said:
        the quickest of the last 20 tells how far apart they are."""
        self.quickest, self.counted = min(self.quickest, now - self.pc_start - self.mic.end - PIECE), self.counted + 1
        if self.counted < 20:
            return
        if abs(self.quickest) > PIECE:
            self.pc_start, self.together, self.seen = self.pc_start + self.quickest, None, []
        self.quickest, self.counted = 1 << 60, 0

    def feed(self, sound):
        self.mic.add(np.frombuffer(sound, "<i2").astype(float))

    def go(self, pc_length, out):
        """Gives out(piece) for each 100 ms that's done. Whether it got through all it was given: else what the PC played with the rest isn't here yet."""
        while self.at + N <= self.mic.end:
            if self.shift is not None and self.at - self.delay() + N > pc_length - self.pc_start and self.mic.end - self.at < self.WAIT:
                return False
            if self.at - self.looked >= self.EVERY:
                self.looked = self.at
                self.find(self.at + N)
            self.sum += np.fft.irfft(self.step(), N) * WINDOW / 2
            self.ready.append(self.sum[:H].copy())
            self.sum[:-H] = self.sum[H:].copy()
            self.sum[-H:] = 0
            self.at += H
            self.waiting += H
            if self.waiting >= PIECE:
                self.give(out)
        return True

    def give(self, out):
        sound = np.concatenate(self.ready)
        self.ready, self.waiting = [sound[PIECE:]], len(sound) - PIECE
        found = self.shift is not None and self.at - self.heard < RATE
        out(HEAD.pack(min(self.more / self.rest, 1e6) if self.rest > 0 else 99, found) + np.clip(np.rint(sound[:PIECE]), -32768, 32767).astype("<i2").tobytes())
        self.more = self.rest = 0.0

    def delay(self):
        return self.shift + self.slope * (self.at - self.since)

    def step(self):
        """The next 32 ms of the microphone without the PC's sound, as frequencies."""
        mic = np.fft.rfft(self.mic.get(self.at, N) * WINDOW)
        if self.shift is None:
            return mic
        whole = int(np.floor(self.delay()))
        sound = self.pc(self.pc_start + self.at - whole, N)
        if np.abs(sound).sum() > 5 * N:
            self.heard = self.at
        self.played[:, 1:] = self.played[:, :-1].copy()
        self.played[:, 0] = np.fft.rfft(sound * WINDOW) * np.exp(-2j * np.pi * np.arange(F) / N * (self.delay() - whole))
        loud = np.vdot(self.played, self.played).real
        if not loud and not self.hang.any():
            return mic
        echo = np.einsum("ft,ft->f", self.gains, self.played)
        clean = mic - echo
        power = clean.real ** 2 + clean.imag ** 2
        if loud / self.played.size > 1e3:
            self.learn(clean, power)
        self.before = 0.95 * self.before + 0.05 * np.vdot(mic, mic).real
        self.after = 0.95 * self.after + 0.05 * power.sum()
        there = np.add.reduceat(power, BANDS)[:-1]
        self.hang = np.maximum(np.add.reduceat(echo.real ** 2 + echo.imag ** 2, BANDS)[:-1], self.TAIL * self.hang)
        self.hang[self.hang < 1] = 0
        most = self.usual * self.hang
        self.more, self.rest = self.more + there.sum(), self.rest + most.sum()
        self.usual = np.clip(self.usual * np.where(there > most, 1 + self.UP, 1 - self.UP * self.HIGH / (1 - self.HIGH)), 1e-4, 4)
        if self.after > 1.5 * self.before + 1e6:  # it made things worse: from the beginning
            self.restart()
            return mic
        return clean

    def learn(self, clean, power):
        self.left = 0.7 * self.left + 0.3 * power
        weight = 1 / np.maximum(self.left, 1e3)
        way = np.matmul(self.spread, self.played[:, :, None])[:, :, 0]
        gain = weight / (self.KEEP + weight * np.einsum("ft,ft->f", self.played.conj(), way).real)
        self.gains += way.conj() * (gain * clean)[:, None]
        way *= np.sqrt(gain)[:, None]
        np.multiply(way[:, :, None], way.conj()[:, None, :], out=self.outer)
        self.spread -= self.outer
        self.spread *= 1 / self.KEEP
        self.frames += 1
        if self.frames % 16 == 0:  # never grows without end while nothing new comes
            size = np.einsum("ftt->f", self.spread).real
            if size.max() > 10:
                self.spread *= np.minimum(1, 10 / size)[:, None, None]

    def find(self, end):
        """Where the PC's sound stands in the microphone's, from the last two seconds of both, to a part of a sample."""
        start = max(0, end - self.LOOK)
        count = end - start
        played = self.pc(self.pc_start + start, count)
        if count < RATE or np.abs(played).mean() < 20:
            return
        size = 2 * self.LOOK
        both = np.fft.rfft(self.mic.get(start, count), size) * np.fft.rfft(played, size).conj()
        both /= np.abs(both) + 1e-9
        both[:200 * size // RATE] = both[6000 * size // RATE:] = 0
        self.together = both if self.together is None else 0.6 * self.together + 0.4 * both

        def places(spectrum):
            line = np.abs(np.fft.irfft(spectrum, size))
            return np.concatenate([line[-self.EARLY:], line[:self.LATE]])
        line, now = places(self.together), places(both)
        place = int(np.argmax(line))
        if line[place] < self.CLEAR * line.std() or not 13 <= place < len(line) - 13:
            return
        top = place - 12 + int(np.argmax(now[place - 12:place + 13]))
        a, b, c = now[top - 1:top + 2]
        lag = top - self.EARLY + 0.5 * (a - c) / (a - 2 * b + c - 1e-12)
        self.follow(start + count / 2, end, lag)
        want = lag - self.AHEAD
        if self.shift is not None and -64 <= want - (self.shift + self.slope * (end - N - self.since)) <= 400:
            return
        self.shift, self.since = want, end - N
        self.found.append((round(end / RATE, 1), round(lag / 16, 1)))
        self.restart()

    def follow(self, when, end, lag):
        """Two clocks (a USB microphone, Bluetooth speakers) don't run alike: the delay grows or shrinks all the time, and the filter goes along."""
        if self.seen and abs(lag - self.seen[-1][1]) > 12:
            self.seen = []
        self.seen = [*self.seen, (when, lag)][-self.POINTS:]
        if len(self.seen) < 5:
            return
        times, lags = np.array(self.seen).T
        times, lags = times - times.mean(), lags - lags.mean()
        slope = float(times @ lags / (times @ times))
        if np.abs(lags - slope * times).max() >= 1.5 or abs(slope) >= 6e-4:
            return
        if self.shift is not None:
            self.shift, self.since = self.shift + self.slope * (end - N - self.since), end - N
        self.slope = slope
        if abs(slope - self.learned) >= 8e-6:  # what it learned with the two clocks apart is wrong by now: it learns as fast as at the beginning
            self.learned = slope
            self.trust()


class PCSound:
    """What the PC plays, 16 kHz mono, straight from Windows' own mix. Windows gives nothing while nothing plays: those times are silence, so a
    sound always stands at the moment it was played. Only in memory."""
    LOOPBACK, CONVERT, SILENT = 0x00020000, 0x80000000 | 0x08000000, 0x2
    SLACK, QUIET = 500_000, RATE * 6 // 100  # 50 ms (in 100 ns): less between two packets is only Windows being late; 60 ms: anything new is here by then

    def __init__(self):
        self.kept, self.lock, self.began, self.ended = Kept(), threading.Lock(), self.clock(), 0

    @staticmethod
    def clock():
        """Windows' clock, in 100 ns."""
        return time.perf_counter_ns() // 100

    def now(self):
        return (self.clock() - self.began) * RATE // 10_000_000

    def length(self):
        """Up to where it's known what the PC played."""
        return max(self.kept.end, self.now() - self.QUIET)

    def get(self, start, size):
        with self.lock:
            return self.kept.get(start, size).copy()

    def add(self, sound, when):
        """Samples that began to play at this time of Windows' clock."""
        with self.lock:
            if when - self.ended > self.SLACK:  # nothing was played for a while
                quiet = min((when - self.began) * RATE // 10_000_000, self.now()) - self.kept.end
                if quiet > Kept.SIZE:
                    self.kept.first = self.kept.end = self.kept.end + quiet - Kept.SIZE
                    quiet = Kept.SIZE
                self.kept.add(np.zeros(max(0, quiet)))
            self.kept.add(sound)
            self.ended = when + len(sound) * 10_000_000 // RATE

    def listen(self):
        ctypes.windll.ole32.CoInitializeEx(None, 0)
        while True:
            try:
                self._listen()
            except OSError:  # other speakers now, or none: tried again in a moment
                pass
            time.sleep(0.5)

    def _listen(self):
        P, U, things = ctypes.c_void_p, ctypes.c_uint32, []

        def new():
            things.append(P())
            return things[-1], (P, ctypes.addressof(things[-1]))

        def speakers():
            """The speakers Windows uses now, and their name."""
            device, out = new()
            call(finder, 4, (ctypes.c_int, 0), (ctypes.c_int, 0), out)
            text = P()
            call(device, 5, (P, ctypes.addressof(text)))
            name = ctypes.wstring_at(text.value)
            ctypes.windll.ole32.CoTaskMemFree(text)
            return device, name
        try:
            finder, _ = new()
            ctypes.OleDLL("ole32").CoCreateInstance(ctypes.byref(GUID("BCDE0395-E52F-467C-8E3D-C4579291692E")), None, 23,
                                                    ctypes.byref(GUID("A95664D2-9614-4F35-A746-DE8DB63617E6")), ctypes.byref(finder))
            device, name = speakers()
            client, out = new()
            which = GUID("1CB9AD4C-DBFA-4C32-B178-C2F568A703B2")
            call(device, 3, (P, ctypes.addressof(which)), (w.DWORD, 23), (P, None), out)
            form = WAVEFORMATEX(WAVE_FORMAT_PCM, 1, RATE, RATE * 2, 2, 16, 0)
            call(client, 3, (ctypes.c_int, 0), (w.DWORD, self.LOOPBACK | self.CONVERT), (ctypes.c_longlong, 5_000_000), (ctypes.c_longlong, 0),
                 (P, ctypes.addressof(form)), (P, None))
            taker, out = new()
            which = GUID("C8ADBD64-E71E-48A0-A4DE-185C395CD317")
            call(client, 14, (P, ctypes.addressof(which)), out)
            call(client, 10)
            try:
                for turn in range(1, 1 << 60):
                    time.sleep(0.005)
                    self._take(taker)
                    if turn % 200 == 0:
                        other = speakers()[1]
                        call(things.pop(), 2)
                        if other != name:
                            return  # headphones were plugged in, or other speakers chosen
            finally:
                call(client, 11)
        finally:
            for thing in reversed(things):
                if thing:
                    call(thing, 2)

    def _take(self, taker):
        P, U, count = ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32()
        while True:
            call(taker, 5, (P, ctypes.addressof(count)))
            if not count.value:
                return
            data, frames, flags, when = P(), U(), U(), ctypes.c_uint64()
            call(taker, 3, (P, ctypes.addressof(data)), (P, ctypes.addressof(frames)), (P, ctypes.addressof(flags)), (P, None), (P, ctypes.addressof(when)))
            try:
                size = frames.value * 2
                sound = bytes(size) if flags.value & self.SILENT else ctypes.string_at(data, size)
            finally:
                call(taker, 4, (U, frames.value))
            self.add(np.frombuffer(sound, "<i2").astype(float), when.value)


def warm():
    """The first pieces would take longer than the rest."""
    noise = np.sin(np.arange(Filter.LOOK) ** 2 % 997) * 500
    it = Filter(lambda start, size: noise[:size])
    it.shift = 0
    for _ in range(12):
        it.feed(noise[:PIECE].astype("<i2").tobytes())
        it.go(1 << 60, lambda piece: None)


def main():
    given, out = sys.stdin.buffer, sys.stdout.buffer
    ctypes.windll.kernel32.SetPriorityClass(ctypes.c_void_p(-1), 0x8000)  # a little before the others: the user's voice waits for it
    pc = PCSound()
    it = Filter(pc.get)
    warm()
    threading.Thread(target=pc.listen, daemon=True).start()
    out.write(bytes(HEAD.size))
    out.flush()
    late = 0
    while len(sound := given.read(PIECE * 2)) == PIECE * 2:
        if not it.mic.end:
            it.pc_start = pc.now() - PIECE  # both are counted in samples from here on
        it.keep_together(pc.now())
        it.feed(sound)
        # What the PC played with the end of this piece may be a few ms behind it: worth those, but never a whole piece, and not each time if that didn't help.
        until = time.perf_counter() + (0.05 if late % 20 == 0 else 0)
        while not (done := it.go(pc.length(), out.write)) and time.perf_counter() < until:
            time.sleep(0.002)
        late = 0 if done else late + 1
        out.flush()


if __name__ == "__main__":
    main()
