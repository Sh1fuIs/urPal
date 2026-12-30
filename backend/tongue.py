"""Which language a text is in, by Windows' own detector (elscore.dll, there since Windows 7). It works on this PC alone, for some hundred and fifty languages, in about a millisecond, and no list of words is needed
here. It's for a page or an app that doesn't say its language, or says the one its template was made with: "Senden" counted as an English button that does no harm there."""
import ctypes
import functools
import threading

LEAST, MOST = 40, 1500  # letters a text needs to be judged by, and as much of it as is looked at
WAIT = 0.1  # seconds a page gets to hand over its words for it
ENGLISH, NOT_NAMED = 0x09, 0x1000  # in Windows' numbers for languages, the first without the country; a language that Windows has no number for
FIRST_OF = 3  # languages it could be, the likeliest first, among which English counts as English: most names on buttons are short, and an English page mustn't be taken for a foreign one
DETECTS = (0xCF7E00B1, 0x909B, 0x4D95, (0xA8, 0xF4, 0x61, 0x1F, 0x7C, 0x37, 0x77, 0x02))


class Guid(ctypes.Structure):
    _fields_ = [("one", ctypes.c_uint32), ("two", ctypes.c_uint16), ("three", ctypes.c_uint16), ("four", ctypes.c_ubyte * 8)]


class Wanted(ctypes.Structure):  # MAPPING_ENUM_OPTIONS
    _fields_ = [("size", ctypes.c_size_t), *((name, ctypes.c_void_p) for name in ("category", "from_language", "to_language", "from_script", "to_script", "from_type", "to_type")),
                ("which", ctypes.POINTER(Guid)), ("flags", ctypes.c_uint)]


class Range(ctypes.Structure):  # MAPPING_DATA_RANGE
    _fields_ = [("first", ctypes.c_uint32), ("last", ctypes.c_uint32), ("told", ctypes.c_void_p), ("told_length", ctypes.c_uint32), ("data", ctypes.c_void_p), ("bytes", ctypes.c_uint32),
                ("type", ctypes.c_void_p), ("actions", ctypes.c_void_p), ("count", ctypes.c_uint32), ("shown", ctypes.c_void_p)]


class Bag(ctypes.Structure):  # MAPPING_PROPERTY_BAG
    _fields_ = [("size", ctypes.c_size_t), ("ranges", ctypes.POINTER(Range)), ("count", ctypes.c_uint32), ("service", ctypes.c_void_p), ("service_bytes", ctypes.c_uint32), ("caller", ctypes.c_void_p),
                ("caller_bytes", ctypes.c_uint32), ("context", ctypes.c_void_p)]


@functools.lru_cache(maxsize=1)
def detector():
    """(the library, its detector of languages), looked for once and kept; None where Windows has none."""
    try:
        library = ctypes.WinDLL("elscore")
        library.MappingRecognizeText.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p, ctypes.POINTER(Bag)]
        which = Guid(*DETECTS[:3], (ctypes.c_ubyte * 8)(*DETECTS[3]))
        wanted, found, count = Wanted(size=ctypes.sizeof(Wanted), which=ctypes.pointer(which)), ctypes.c_void_p(), ctypes.c_uint32()
        if library.MappingGetServices(ctypes.byref(wanted), ctypes.byref(found), ctypes.byref(count)) or not count.value:
            return None
        return library, found
    except (OSError, AttributeError):
        return None


def warm():
    """Its first answer takes some 50 ms, for its tables: asked for in the background while a task starts. Every later one a tenth of one."""
    if not detector.cache_info().currsize:
        threading.Thread(target=likely, args=("These words are only here to be read once.",), daemon=True, name="urPal knows languages").start()


def likely(text):
    """The languages this text could be in, the likeliest first, by their names ("de", "pt"); [] when nothing can be said."""
    text = " ".join(str(text or "").split())[:MOST]
    got = detector() if sum(c.isalpha() for c in text) >= LEAST else None
    if not got:
        return []
    library, service = got
    bag = Bag(size=ctypes.sizeof(Bag))
    if library.MappingRecognizeText(service, text, len(text.encode("utf-16-le")) // 2, 0, None, ctypes.byref(bag)):
        return []
    try:
        told = bag.ranges[0] if bag.count else None
        return [name for name in ctypes.wstring_at(told.data, told.bytes // 2).split("\0") if name] if told and told.data else []
    finally:
        library.MappingFreePropertyBag(ctypes.byref(bag))


def of(text):
    """Windows' number for the language a text is in; 0 when it can't be told, or could be English as well."""
    names = likely(text)
    if not names or any(name.split("-")[0] == "en" for name in names[:FIRST_OF]):
        return ENGLISH if names and names[0].split("-")[0] == "en" else 0
    try:
        return ctypes.windll.kernel32.LocaleNameToLCID(names[0], 0) & 0xFFFF or NOT_NAMED
    except (OSError, AttributeError):
        return 0


def there(here, says, words):
    """The language of a page or a window: the one it says it's in (says, 0 for none), unless that's none or English and its own words are in another. here: its window and title,
    words: gives (what its buttons say, all it says), only asked for then and once for each page. Many pages say English because their template did; a page's "Senden" sent with no
    card there. When the buttons or the whole are English it's English: a list of German mails doesn't make a German program."""
    if says and says & 0x3FF != ENGLISH:
        return says
    if here not in KEPT:
        told = [of(text) for text in words()]
        if not any(told):
            return says  # too few words yet, or a mix: the next look may know
        KEPT[here] = ENGLISH if any(one & 0x3FF == ENGLISH for one in told if one != NOT_NAMED) else next(filter(None, told))
        while len(KEPT) > PAGES:
            del KEPT[next(iter(KEPT))]
    return KEPT[here]


KEPT, PAGES = {}, 60  # (window, title): the language its words are in; pages kept
