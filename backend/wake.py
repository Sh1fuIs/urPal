"""The wake word: "Hey Pal" turns voice mode on. Off until the user turns it on in the main window.

Everything before it stays on this PC: the microphone is heard here, and urPal's own listener (own_ear.py) writes down only how somebody begins to speak. Nothing of that is saved, logged or
sent. Once it was said, voice mode starts, and gets what was said with it: "Hey Pal, open my calendar" is one sentence, and its end must not be lost while Gemini connects.
The page asks again and again (library "wake"); while nobody asks, the microphone is closed."""
import array
import collections
import ctypes
import re
import threading
import time

import agent
import live_mode
import mic
import own_ear

HEY, PAL = {"hey", "hay", "hei", "hi"}, {"pal", "paul", "pall"}  # how it's written down: "Paul" is the same sound in many accents
WAIT = 5  # seconds one question of the page waits for it
GRACE = 3  # and how long the microphone stays open for the next question
KEEPS = 6  # seconds it stands, once heard, until voice mode takes it
LOUD = 250  # of 32,768: less is no voice meant for a microphone
QUIET, PAUSE, OVER = 3, 3, 9  # pieces of 0.1 s without a voice: before somebody begins to speak, the end of a phrase, the end of what they say
ASKS = (8, 12, 17)  # pieces after they began, when it's looked at while they still speak
LONGEST = 24  # it's at the beginning or not at all
REST = 30  # quiet seconds after which voice mode, started by it, goes back to waiting


def after(words):
    """What was said after "Hey Pal", "" for only that; None when it didn't begin with it."""
    said = re.match(r"\W*(\w+)\W+(\w+)\b\W*(.*)", str(words or "").casefold(), re.S)
    return said[3].strip() if said and said[1] in HEY and said[2] in PAL else None


def called(words):
    """Whether "Hey Pal" is anywhere in this: somebody calls from the other end of the room, and a video talks before it."""
    each = re.findall(r"\w+", str(words or "").casefold())
    return any(one in HEY and other in PAL for one, other in zip(each, each[1:]))


def locked():
    """Whether Windows is locked or asks for a password: nobody there can see what voice mode does."""
    user32 = ctypes.WinDLL("user32")
    user32.OpenInputDesktop.restype, user32.CloseDesktop.argtypes = ctypes.c_void_p, [ctypes.c_void_p]
    desk = user32.OpenInputDesktop(0, False, 0x0100)  # DESKTOP_SWITCHDESKTOP: refused for the desktop of the lock screen
    if desk:
        user32.CloseDesktop(desk)
    return not desk


class Waiter:
    def __init__(self, ear):
        self.ear, self.lock, self.heard = ear, threading.RLock(), threading.Event()
        self.before, self.talk, self.length, self.quiet = collections.deque(maxlen=6), None, 0, QUIET
        self.kept, self.rest, self.more, self.voices, self.at, self.to = [], "", False, 0, 0, None
        self.until, self.over = time.time() + WAIT + GRACE, False
        self.mic = mic.Mic(self.hear)

    def start(self):
        """OSError when the microphone doesn't open."""
        self.mic.start()
        threading.Thread(target=self._keep, daemon=True, name="urPal waits for Hey Pal").start()

    def _keep(self):
        while not self.over and time.time() < self.until:
            time.sleep(0.2)
        if not self.over:
            stop(self)

    def hear(self, sound):
        with self.lock:
            if self.to:
                return self.to(sound)
            samples = array.array("h", sound[:len(sound) // 2 * 2])
            voice = bool(samples) and max(max(samples), -min(samples)) >= LOUD and mic.pitch(sound) >= mic.VOICE
            if self.at:
                self.kept.append(sound)
                self.more = self.more or voice and self.quiet >= 2
                self.voices, self.quiet = self.voices + voice, 0 if voice else self.quiet + 1
                if time.time() - self.at > KEEPS:  # nobody took it: a card was up, say
                    self.forget()
                return
            if self.talk is None:
                self.before.append(sound)
                if not voice:
                    self.quiet += 1
                elif self.quiet >= QUIET:
                    self.talk, self.length, self.quiet = list(self.before), 1, 0
                else:
                    self.quiet = 0
                return
            self.length, self.quiet = self.length + 1, 0 if voice else self.quiet + 1
            if self.length <= LONGEST:
                self.talk.append(sound)
                if self.length in ASKS or self.quiet == PAUSE:
                    talk = self.talk
                    self.ear.ask(b"".join(talk), lambda words: self.wrote(talk, words))
            if self.quiet >= OVER:
                self.talk = None
                self.before.clear()

    def wrote(self, talk, words):
        rest = after(words)
        if rest is None or locked():
            return
        with self.lock:
            if self.at or self.to or self.over:
                return
            self.kept, self.rest, self.more, self.voices, self.at = list(talk), rest, False, 0, time.time()
            self.heard.set()
        agent.log_line("WAKE WORD heard")

    def alone(self):
        """Whether only "Hey Pal" was said, and its last sound has died away: that's no request."""
        return not (self.rest or self.more) and self.quiet >= 1 and self.voices <= 2

    def forget(self):
        self.kept, self.at, self.talk, self.quiet = [], 0, None, QUIET
        self.before.clear()
        self.heard.clear()


here, lock = None, threading.Lock()


def stop(waiter):
    global here
    with lock:
        if here is waiter:
            here = None
    waiter.over = True
    waiter.mic.stop()
    if not agent.VOICE_ON.is_set():
        own_ear.stop_later()


def wait():
    """For the page: waits a while for "Hey Pal". {"woke"}: it was said. {"waiting": False}: it can't be heard now."""
    global here
    if agent.VOICE_ON.is_set():
        return {"woke": False, "waiting": False}
    with lock:
        waiter = here
        if not waiter or waiter.ear.over:
            ear = own_ear.start(agent.DATA / "cohere", live_mode.languages())
            if not ear:
                return {"woke": False, "waiting": False}
            if waiter:
                waiter.ear = ear  # the listener fell over: another one goes on
            else:
                waiter = Waiter(ear)
                try:
                    waiter.start()
                except OSError as error:
                    agent.log_line(f"WAKE WORD: {error}")
                    return {"woke": False, "waiting": False}
                here = waiter
        waiter.until = time.time() + WAIT + GRACE
    waiter.heard.wait(WAIT)
    with waiter.lock:  # told once: a page that can't start voice mode now isn't told again and again, and of two pages only one. Real: both turned voice mode on, and everything was done twice
        woke = waiter.heard.is_set()
        waiter.heard.clear()
    return {"woke": woke, "waiting": True}


def hand_to(feed):
    """Voice mode starts. Whether "Hey Pal" started it: then feed gets what was said with it, and what comes until release()."""
    waiter = here
    if not waiter:
        return False
    with waiter.lock:
        woke = bool(waiter.at) and time.time() - waiter.at <= KEEPS
        for sound in waiter.kept if woke and not waiter.alone() else ():
            feed(sound)
        waiter.to = feed if woke else lambda sound: None
        waiter.until = time.time() + 2 * KEEPS
    return woke


def release():
    """Voice mode has the microphone itself now."""
    if here:
        stop(here)
