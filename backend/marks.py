"""Numbers drawn on the frames Fast urPal sends, one on each clickable thing, so Gemini clicks "number 12" instead of
guessing a spot on a small, soft video frame; and the red cross on a close-up. Works on the plain PNGs
desktop_apps._capture makes (8-bit RGB, one IDAT, no filtering), without an image library: urPal's Python has none."""
import struct
import zlib

# 3x5 digits, drawn at SCALE: big enough to read on a 768-pixel frame, small enough not to hide much.
FONT = {
    "0": ("111", "101", "101", "101", "111"), "1": ("010", "110", "010", "010", "111"),
    "2": ("111", "001", "111", "100", "111"), "3": ("111", "001", "111", "001", "111"),
    "4": ("101", "101", "111", "001", "001"), "5": ("111", "100", "111", "001", "111"),
    "6": ("111", "100", "111", "101", "111"), "7": ("111", "001", "010", "010", "010"),
    "8": ("111", "101", "111", "101", "111"), "9": ("111", "101", "111", "001", "111"),
}
SCALE = 2
PAD = 2
BACK = (255, 214, 0)  # yellow: stands out on light and dark apps
INK = (0, 0, 0)
CROSS = (255, 0, 40)


def decode(png):
    """(width, height, pixels) of a PNG made by desktop_apps._capture: pixels is RGB, row after row."""
    if png[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not a PNG")
    at, width, height, data = 8, 0, 0, b""
    while at < len(png):
        size = struct.unpack(">I", png[at:at + 4])[0]
        kind, body = png[at + 4:at + 8], png[at + 8:at + 8 + size]
        if kind == b"IHDR":
            width, height, depth, colour = struct.unpack(">IIBB", body[:10])
            if (depth, colour) != (8, 2):
                raise ValueError("not 8-bit RGB")
        elif kind == b"IDAT":
            data += body
        at += 12 + size
    raw = zlib.decompress(data)
    stride = width * 3 + 1
    if any(raw[row * stride] for row in range(height)):
        raise ValueError("filtered rows")
    pixels = bytearray(b"".join(raw[row * stride + 1:(row + 1) * stride] for row in range(height)))
    return width, height, pixels


def encode(width, height, pixels):
    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF)

    stride = width * 3
    raw = b"".join(b"\x00" + bytes(pixels[row * stride:(row + 1) * stride]) for row in range(height))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b""))


def _box(pixels, width, height, x1, y1, x2, y2, colour):
    x1, x2 = max(0, x1), min(width, x2)
    if x1 >= x2:
        return
    row = bytes(colour) * (x2 - x1)
    for y in range(max(0, y1), min(height, y2)):
        start = (y * width + x1) * 3
        pixels[start:start + len(row)] = row


def label_size(text):
    return len(text) * 4 * SCALE - SCALE + 2 * PAD, 5 * SCALE + 2 * PAD


def _label(pixels, width, height, x, y, text):
    """text in black on a yellow box whose top-left corner is at x, y (moved inside the frame if needed)."""
    w, h = label_size(text)
    x, y = min(max(0, x), max(0, width - w)), min(max(0, y), max(0, height - h))
    _box(pixels, width, height, x, y, x + w, y + h, BACK)
    for i, digit in enumerate(text):
        left = x + PAD + i * 4 * SCALE
        for r, line in enumerate(FONT[digit]):
            for c, bit in enumerate(line):
                if bit == "1":
                    _box(pixels, width, height, left + c * SCALE, y + PAD + r * SCALE,
                         left + (c + 1) * SCALE, y + PAD + (r + 1) * SCALE, INK)


def numbered(png, places):
    """The frame with a number on each place: places is [(number, x, y)], x and y on the 0-1000 grid, where the
    number's top-left corner goes (a control's top-left corner)."""
    width, height, pixels = decode(png)
    for number, x, y in places:
        _label(pixels, width, height, x * width // 1000, y * height // 1000, str(number))
    return encode(width, height, pixels)


def centred(width, height, pixels, x, y):
    """The picture with the spot x, y (its own pixels) in its middle: what lies beyond its edges is left grey."""
    wide, high = 2 * max(x, width - x), 2 * max(y, height - y)
    if (wide, high) == (width, height):
        return width, height, pixels
    left, out = (wide // 2 - x) * 3, bytearray(b"\x80" * (wide * high * 3))
    for row in range(height):
        start = (high // 2 - y + row) * wide * 3 + left
        out[start:start + width * 3] = pixels[row * width * 3:(row + 1) * width * 3]
    return wide, high, out


def crossed(png, x, y):
    """The close-up with a thin red cross through x, y (0-1000 across it): where Gemini guessed. The cross is always in its middle: asked for the exact spot, Gemini answers
    500, 500 for "just there" in 16 of 20 close-ups, and beside a window's edge the middle of the crop was another spot (a panel's "Close" was missed that way in four rounds)."""
    width, height, pixels = decode(png)
    cx, cy = x * width // 1000, y * height // 1000
    width, height, pixels = centred(width, height, pixels, cx, cy)
    cx, cy = width // 2, height // 2
    arm = max(6, min(width, height) // 12)
    _box(pixels, width, height, cx - arm, cy - 1, cx + arm + 1, cy + 1, CROSS)
    _box(pixels, width, height, cx - 1, cy - arm, cx + 1, cy + arm + 1, CROSS)
    return encode(width, height, pixels)
