"""Sets a slider, a dial or a stepper that an app draws itself to a number, by what it shows: Windows lists nothing there, no box takes the cursor, and Gemini's own way was a drag by eye, a look, another drag. Real (Dec 28):
"23.5" was typed into a drawn slider three times, 3 s each for a cursor that never came, and the request was given up: "the sliders do not react". What it does is what a person does: turn it one notch, see which number beside it
changes and by how much, and go the rest of the way. No names and no kinds of app: the number that changes is the one."""
import re
import time

NUMBER = re.compile(r"\s*([+\-−–]?)\s*(\d+(?:[.,]\d+)?)\s*(\D{0,6}?)\s*")  # with what it's counted in: "23.5 °C", "65%", "20 min"
MORE, LESS = "+＋", "-−–—_"  # what's drawn on the two buttons of a stepper
SAME_SPOT = 14  # of 1000: a number that far from where it was is the same one
MOST_NOTCHES, MOST_CLICKS, TRIES = 90, 60, 3
SETTLE = .12  # seconds until what was turned is drawn
HANDLE = 110  # of 1000: a thing wider or higher than that isn't a handle, but a box or a button. Real: a fader's knob of 40 pixels was 79 in a window 510 high
LOOKS_FOR = 5  # seconds that are spent on finding what turns it; then it's typed, as before
PROBE = 30  # of 1000: how far a handle is pulled to see what that does


def number(text):
    """The number a text is, or None when it's more than that."""
    found = NUMBER.fullmatch(str(text or ""))
    return float(found[2].replace(",", ".")) * (-1 if found[1] and found[1] != "+" else 1) if found else None


def words(text):
    return re.findall(r"[^\W_]+", str(text or "").casefold())


def far(one, other):
    """How far apart two things are, a row counting for more than a column."""
    return abs(one["x"] - other["x"]) + 2 * abs(one["y"] - other["y"])


def meant(items, into):
    """The word on the screen that they call it by: the one that shares the most of its words with it."""
    said, best = words(into), None
    for item in items:
        own = words(item["name"])
        shared = len(set(own) & set(said))
        if shared and not item.get("wordless"):
            score = shared / len(set(own)), shared
            if best is None or score > best[0]:
                best = score, item
    return best[1] if best else None


def reads(items, into):
    """The number that stands with what they call into, as it's written there: "" when none does, or when another is about as near (the numbers of a scale)."""
    label = meant(items, into)
    near = sorted((far(label, i), i["name"]) for i in belong(items, label, [i for i in items if is_number(i)])) if label else []
    return near[0][1] if near and (len(near) == 1 or near[1][0] > 1.5 * near[0][0]) else ""


def is_label(item):
    return not item.get("wordless") and number(item["name"]) is None and bool(words(item["name"]))


def is_number(item):
    return not item.get("wordless") and number(item["name"]) is not None


def belong(items, label, those):
    """Which of those stand with a label: the ones that have no other label nearer, above them or beside them."""
    labels = [i for i in items if is_label(i)]
    return [n for n in those if min((i for i in labels if i["y"] <= n["y"] + SAME_SPOT), key=lambda i: far(i, n), default=None) is label]


def named_at(items, x, y):
    """The word that stands at a spot, there or above it: "Heat" for a place on the slider under it."""
    here = {"x": x, "y": y}
    return min((i for i in items if is_label(i) and i["y"] <= y + SAME_SPOT), key=lambda i: far(i, here), default=None)


def is_theirs(spot, label, items):
    """Whether a handle has no other label nearer than that one."""
    return bool(belong(items, label, [spot]))


def at_its_place(items, one):
    """What the number at that place says now, or None."""
    near = [i for i in items if is_number(i) and abs(i["y"] - one["y"]) <= SAME_SPOT and abs(i["x"] - one["x"]) <= 3 * SAME_SPOT]
    return min(near, key=lambda i: abs(i["x"] - one["x"]), default=None)


def turned(before, after, numbers, shift=(0, 0)):
    """The numbers that say something else now: [(what it says now, by how much), ...]. shift: how far they went meanwhile."""
    found = []
    for one in numbers:
        now = at_its_place(after, {"x": one["x"] + shift[0], "y": one["y"] + shift[1]})
        if now and number(now["name"]) != number(one["name"]):
            found.append((dict(now, gone=tuple(shift), was=one), number(now["name"]) - number(one["name"])))
    return found


def stepper(items, one):
    """(the button for less, the button for more) beside a number, or None: two signs, or two of one size with nothing on them that can be read, the same way off on both sides."""
    row = [i for i in items if i is not one and not is_number(i) and abs(i["y"] - one["y"]) <= SAME_SPOT and abs(i["x"] - one["x"]) <= 200]
    less, more = ([i for i in row if i["name"].strip() and i["name"].strip() in signs] for signs in (LESS, MORE))
    if less and more:
        return min(less, key=lambda i: far(i, one)), min(more, key=lambda i: far(i, one))
    plain = [i for i in row if i.get("wordless") or i in less or i in more]
    left, right = (min((i for i in plain if (i["x"] < one["x"]) is side), key=lambda i: far(i, one), default=None) for side in (True, False))
    if left and right and abs((one["x"] - left["x"]) - (right["x"] - one["x"])) <= SAME_SPOT and all(abs(a - b) <= SAME_SPOT / 2 for a, b in zip(left.get("size") or (0, 0), right.get("size") or (0, 0))):
        return left, right
    return None


def set_to(read, into, value, click, scroll, drag, at=None, log=lambda line: None, wait=time.sleep):
    """Sets what they call into to value. read(): the things that are drawn there now, [{name, x, y, size, wordless}, ...], places from 0 to 1000. click(x, y), scroll("up" or "down", notches, x, y) and drag(start, end) do it.
    What it says afterwards as text when it's that number, "" when it doesn't get there but something was turned (the log says what it reads), None when nothing here can be turned."""
    items, until = read(), time.time() + LOOKS_FOR
    label = meant(items, into) or at and min((i for i in items if is_label(i)), key=lambda i: far(i, {"x": at[0], "y": at[1]}), default=None)
    if not label:
        return None
    every, bare = [i for i in items if is_number(i)], [i for i in items if i.get("wordless")]
    if is_number(label):  # called by its number
        numbers, handles = [label], [i for i in bare if min(every, key=lambda n: far(n, i)) is label]
    else:
        numbers, handles = belong(items, label, every), belong(items, label, bare)
        handles += [i for i in bare if not any(i is h for h in handles) and numbers and any(min(every, key=lambda n: far(n, i)) is n for n in numbers)
                    and not any(is_label(o) and o is not label and abs(o["y"] - i["y"]) <= SAME_SPOT for o in items)]  # not what stands in a row with other words: a window's own buttons beside its title
    handles = sorted(handles, key=lambda i: far(i, label))
    if not every or not numbers and not handles:
        return None
    if len(numbers) == 1 and number(numbers[0]["name"]) == value:
        return numbers[0]["name"]

    gone = [0, 0]  # how far the page has gone since: a line that comes up above pushes everything down

    def look(after):
        same = min((i for i in after if i["name"] == label["name"] and not i.get("wordless")), key=lambda i: far(i, label), default=None)
        if same and not is_number(label):
            gone[:] = same["x"] - label["x"], same["y"] - label["y"]
        return after

    def now_at(after, one):
        """What a number says now, also when the page went down or up under it."""
        look(after)
        first = {"x": one["x"] - one.get("gone", (0, 0))[0] + gone[0], "y": one["y"] - one.get("gone", (0, 0))[1] + gone[1]}
        found = at_its_place(after, first)
        return dict(found, gone=tuple(gone)) if found else None

    def changed(spot):
        """(the number that says something else since this was turned, by how much), or None; then whether it has to go back: another one's number changed, or the page went somewhere else."""
        got = turned(items, look(read()), every, gone)
        theirs = [g for g in got if any(g[0]["was"] is n for n in numbers)] or [g for g in got if is_theirs(spot, label, items)]
        return min(theirs, key=lambda g: far(g[0]["was"], spot), default=None), bool(got) or max(map(abs, gone)) > SAME_SPOT

    def there(one):
        return one and abs(number(one["name"]) - value) < 1e-6

    def go_on(one, each, turn, most):
        """The rest of the way, from one notch on: turn(how many, more or less)."""
        for _ in range(TRIES):
            left = (value - number(one["name"])) / each
            many = min(most, round(abs(left)))
            if there(one) or not many:
                break
            turn(many, left > 0)
            wait(SETTLE)
            now = now_at(read(), one)
            if not now or now["name"] == one["name"]:
                break
            one = now
        log(f"'{into[:40]}' reads '{one['name']}' now, asked for {value:g}")
        return one["name"] if there(one) else ""

    for one in numbers:  # its own buttons first: they do nothing else
        pair = stepper(items, one)
        if not pair:
            continue
        first = pair[value > number(one["name"])]
        click(first["x"], first["y"])
        wait(SETTLE)
        got = next(iter(turned(items, look(read()), [one], gone)), None)
        if got:
            other = pair[value <= number(one["name"])]
            log(f"'{into[:40]}' has two buttons beside its number, {got[1]:+g} each")
            return go_on(got[0], got[1], lambda many, on: [click((first if on else other)["x"] + gone[0], (first if on else other)["y"] + gone[1]) for _ in range(many)], MOST_CLICKS)
    for spot in [*handles[:4], *(numbers if len(numbers) == 1 else ())]:
        for way, other in (("up", "down"), ("down", "up")):  # it may stand at one end already
            if time.time() > until:
                return None
            scroll(way, 1, spot["x"], spot["y"])
            wait(SETTLE)
            got, back = changed(spot)
            if got:
                log(f"'{into[:40]}' turns with the wheel, {got[1]:+g} a notch")
                return go_on(got[0], got[1], lambda many, on: scroll(way if on else other, many, spot["x"] + gone[0], spot["y"] + gone[1]), MOST_NOTCHES)
            if back:
                scroll(other, 1, spot["x"], spot["y"])  # another one's, or the page: back to where it was
                wait(SETTLE)
                break
    for spot in [h for h in handles if max(h.get("size") or (0, 0)) <= HANDLE][:3]:
        for side, step in (((1, 0), PROBE), ((1, 0), -PROBE), ((0, -1), PROBE), ((0, -1), -PROBE)):
            if time.time() > until:
                return None
            pulled = spot["x"] + side[0] * step, spot["y"] + side[1] * step
            drag((spot["x"], spot["y"]), pulled)
            wait(SETTLE)
            got, back = changed(spot)
            if back and not got:
                drag(pulled, (spot["x"], spot["y"]))
                wait(SETTLE)
            if got:
                one, held, each = got[0], pulled, got[1] / step
                log(f"'{into[:40]}' goes with its handle, {each:+.3g} for each thousandth")
                for _ in range(2 * TRIES):
                    if there(one):
                        break
                    way = (value - number(one["name"])) / each
                    to = tuple(min(995, max(5, round(held[n] + side[n] * (way or 1)))) for n in (0, 1))
                    if to == held:
                        to = tuple(held[n] + side[n] * (1 if way > 0 else -1) for n in (0, 1))
                    drag(held, to)
                    wait(SETTLE)
                    now = now_at(read(), one)
                    if not now:
                        break
                    went = sum((to[n] - held[n]) * side[n] for n in (0, 1))
                    if number(now["name"]) != number(one["name"]) and went:
                        each = (number(now["name"]) - number(one["name"])) / went
                    one, held = now, to
                log(f"'{into[:40]}' reads '{one['name']}' now, asked for {value:g}")
                return one["name"] if there(one) else ""
    return None
