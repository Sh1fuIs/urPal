"""The microphone with the PC's own sound taken out: Windows' voice capture filter (mfwmaaec.dll, part of Windows) hears
what the speakers play, removes it from the microphone, and lowers steady background noise. No extra packages. mic.py
uses it when it works and the plain microphone when it doesn't. Every call here must come from one thread.
"""
import ctypes
import ctypes.wintypes as w
import uuid

ECHO_AND_NOISE = 0  # SINGLE_CHANNEL_AEC: takes out the speakers' sound, with noise lowering
MORE_COMING = 0x01000000  # DMO_OUTPUT_DATA_BUFFERF_INCOMPLETE
E_NOINTERFACE, E_POINTER = -2147467262, -2147467261


class GUID(ctypes.Structure):
    _fields_ = [("bytes", ctypes.c_ubyte * 16)]

    def __init__(self, text=""):
        super().__init__()
        if text:
            self.bytes[:] = uuid.UUID(text).bytes_le


class KEY(ctypes.Structure):
    _fields_ = [("group", GUID), ("number", w.DWORD)]


class VALUE(ctypes.Structure):  # a PROPVARIANT holding a whole number or a yes/no
    _fields_ = [("kind", w.WORD), ("pad", w.WORD * 3), ("number", ctypes.c_longlong), ("rest", ctypes.c_void_p)]


class MEDIATYPE(ctypes.Structure):
    _fields_ = [("major", GUID), ("sub", GUID), ("fixed", w.BOOL), ("temporal", w.BOOL), ("sample", w.ULONG),
                ("format", GUID), ("unknown", ctypes.c_void_p), ("size", w.ULONG), ("data", ctypes.c_void_p)]


class OUTPUT(ctypes.Structure):
    _fields_ = [("buffer", ctypes.c_void_p), ("status", w.DWORD), ("at", ctypes.c_longlong), ("length", ctypes.c_longlong)]


FILTER = "745057C7-F353-4F2D-A7EE-58434477730E"
MEDIA_OBJECT = "D8AD0F58-5494-4102-97C5-EC798E59BCF4"
SETTINGS = "886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99"
SETTING_GROUP = "6F52C567-0360-4BD2-9617-CCBF1421C939"
MEDIA_BUFFER = "59EFF8B9-938C-4A26-82F2-95CB84CDC837"
AUDIO, PCM, WAVE = ("73647561-0000-0010-8000-00AA00389B71", "00000001-0000-0010-8000-00AA00389B71",
                    "05589F81-C356-11CE-BF01-00AA0055595A")


def call(thing, slot, *args):
    """Calls method number `slot` of a Windows object. args: (ctypes type, value) pairs. Raises OSError if it fails."""
    table = ctypes.cast(thing, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    method = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *[kind for kind, _ in args])(table[slot])
    result = method(thing, *[value for _, value in args])
    if result < 0:
        raise OSError(f"voice filter error {result & 0xFFFFFFFF:#x}")
    return result


class Buffer:
    """The memory the filter writes into, as the IMediaBuffer object it asks for."""

    def __init__(self, size):
        self.size, self.memory, self.used = size, ctypes.create_string_buffer(size), 0
        P, D = ctypes.c_void_p, w.DWORD
        wanted = {uuid.UUID(MEDIA_BUFFER).bytes_le, uuid.UUID("00000000-0000-0000-C000-000000000046").bytes_le}

        def query(this, which, out):
            if not out:
                return E_POINTER
            ok = ctypes.string_at(which, 16) in wanted
            ctypes.c_void_p.from_address(out).value = this if ok else None
            return 0 if ok else E_NOINTERFACE

        def set_length(this, length):
            self.used = min(length, self.size)
            return 0

        def most(this, out):
            D.from_address(out).value = self.size
            return 0

        def where(this, memory, length):
            if memory:
                ctypes.c_void_p.from_address(memory).value = ctypes.addressof(self.memory)
            if length:
                D.from_address(length).value = self.used
            return 0

        L, F = ctypes.c_long, ctypes.WINFUNCTYPE
        self.methods = [F(L, P, P, P)(query), F(w.ULONG, P)(lambda this: 2), F(w.ULONG, P)(lambda this: 1),
                        F(L, P, D)(set_length), F(L, P, P)(most), F(L, P, P, P)(where)]
        self.table = (ctypes.c_void_p * 6)(*[ctypes.cast(m, ctypes.c_void_p).value for m in self.methods])
        self.object = (ctypes.c_void_p * 1)(ctypes.addressof(self.table))
        self.pointer = ctypes.addressof(self.object)


class CleanMic:
    """open(), then read() every few milliseconds for the sound since the last read (16 kHz mono 16-bit), then close()."""

    def __init__(self, sound_format):
        self.format, self.filter, self.started = sound_format, None, False

    def open(self):
        ole = ctypes.OleDLL("ole32")
        self.ole = ole
        self.com = ctypes.windll.ole32.CoInitializeEx(None, 0) >= 0
        thing, settings = ctypes.c_void_p(), ctypes.c_void_p()
        ole.CoCreateInstance(ctypes.byref(GUID(FILTER)), None, 1, ctypes.byref(GUID(MEDIA_OBJECT)), ctypes.byref(thing))
        self.filter = thing
        ref = ctypes.c_void_p
        call(thing, 0, (ref, ctypes.addressof(GUID_SETTINGS)), (ref, ctypes.addressof(settings)))
        try:
            value = VALUE(3, (0, 0, 0), ECHO_AND_NOISE, None)  # VT_I4
            key = KEY(GUID(SETTING_GROUP), 2)
            call(settings, 6, (ref, ctypes.addressof(key)), (ref, ctypes.addressof(value)))
        finally:
            call(settings, 2)
        kind = MEDIATYPE(GUID(AUDIO), GUID(PCM), True, False, 2, GUID(WAVE), None, ctypes.sizeof(self.format),
                         ctypes.addressof(self.format))
        call(thing, 9, (w.DWORD, 0), (ref, ctypes.addressof(kind)), (w.DWORD, 0))
        call(thing, 18)
        self.started = True
        self.buffer = Buffer(32000)

    def read(self):
        sound = []
        while True:
            self.buffer.used = 0
            out, status = OUTPUT(self.buffer.pointer, 0, 0, 0), w.DWORD()
            call(self.filter, 22, (w.DWORD, 0), (w.DWORD, 1), (ctypes.c_void_p, ctypes.addressof(out)),
                 (ctypes.c_void_p, ctypes.addressof(status)))
            if self.buffer.used:
                sound.append(self.buffer.memory.raw[:self.buffer.used])
            if not out.status & MORE_COMING:
                return b"".join(sound)

    def close(self):
        if self.filter:
            try:
                if self.started:
                    call(self.filter, 19)
            except OSError:
                pass
            call(self.filter, 2)
            self.filter = None
        if getattr(self, "com", False):
            ctypes.windll.ole32.CoUninitialize()
            self.com = False


GUID_SETTINGS = GUID(SETTINGS)
