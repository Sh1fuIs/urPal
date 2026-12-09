"""Write new documents so they open in their app: text formats as text, Word documents as real .docx files.

Gemini only writes text. Saving that text under a binary format's name (.docx, .xlsx, .pdf...) gives a file
the app can't open, so .docx is built properly here and the other binary formats are refused with a format
that does work. Only the Python standard library is used.
"""
import re
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

# Formats whose files aren't text: writing text into them makes a file that won't open.
BINARY = {".doc", ".xls", ".xlsx", ".xlsm", ".ppt", ".pptx", ".pdf", ".odt", ".ods", ".odp", ".pages",
          ".numbers", ".key", ".epub", ".zip", ".7z", ".rar", ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp",
          ".ico", ".tif", ".tiff", ".mp3", ".mp4", ".wav", ".m4a", ".mov", ".avi", ".mkv", ".psd", ".db",
          ".sqlite", ".sqlite3", ".rtf"}
INSTEAD = {".xlsx": ".csv", ".xls": ".csv", ".xlsm": ".csv", ".ods": ".csv", ".numbers": ".csv",
           ".pdf": ".docx", ".doc": ".docx", ".odt": ".docx", ".rtf": ".docx", ".pages": ".docx",
           ".pptx": ".docx", ".ppt": ".docx", ".odp": ".docx", ".key": ".docx"}


class Unsupported(Exception):
    """A format urPal can't write; the message names one that works."""


def check(name):
    """Raise Unsupported when urPal can't make a working file with this name."""
    suffix = Path(name).suffix.casefold()
    if suffix in BINARY:
        better = INSTEAD.get(suffix)
        raise Unsupported(
            f"urPal can't make a working {suffix} file: writing text into it gives a file that won't open. "
            + (f"Use {better} instead ({'opens in Excel' if better == '.csv' else 'a real Word document'})."
               if better else "Use a text format (.txt, .md, .csv, .html) or a Word document (.docx)."))


def write(path, text, exclusive=True):
    """Save `text` as the file at `path` in the right format. Returns the path."""
    path = Path(path)
    check(path.name)
    mode = "x" if exclusive else "w"
    if path.suffix.casefold() == ".docx":
        with open(path, mode + "b") as file:
            file.write(docx_bytes(text))
    else:
        with open(path, mode, encoding="utf-8", newline="") as file:
            file.write(text)
    return path


def as_saved(name, text):
    """The text read_back() should give for a file just written with `text` (Word drops the # and ** marks)."""
    if Path(name).suffix.casefold() != ".docx":
        return text
    lines = []
    for line in text.replace("\r\n", "\n").split("\n"):
        heading, bullet = HEADING.match(line), BULLET.match(line)
        line = heading.group(2).strip() if heading else "• " + bullet.group(1) if bullet else line
        lines.append(clean(BOLD.sub(r"\1", line)))
    return "\n".join(lines)


def read_back(path):
    """The text a saved file holds, to check it saved right (a .docx is opened as Word would)."""
    path = Path(path)
    if path.suffix.casefold() == ".docx":
        return docx_text(path)
    return path.read_text(encoding="utf-8")


# ---- .docx ------------------------------------------------------------------------------------------------

CONTENT_TYPES = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
    '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
    '<Default Extension="xml" ContentType="application/xml"/>'
    '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
    '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
    '</Types>')
RELS = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
    '</Relationships>')
DOC_RELS = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
    '</Relationships>')
W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'


def style(style_id, name, size, bold=True, space=120):
    return (f'<w:style w:type="paragraph" w:styleId="{style_id}"><w:name w:val="{name}"/><w:basedOn w:val="Normal"/>'
            f'<w:next w:val="Normal"/><w:qFormat/><w:pPr><w:keepNext/><w:spacing w:before="240" w:after="{space}"/></w:pPr>'
            f'<w:rPr>{"<w:b/>" if bold else ""}<w:sz w:val="{size}"/></w:rPr></w:style>')


STYLES = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    f'<w:styles {W}>'
    '<w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:cs="Calibri"/>'
    '<w:sz w:val="22"/></w:rPr></w:rPrDefault><w:pPrDefault><w:pPr><w:spacing w:after="120"/></w:pPr></w:pPrDefault></w:docDefaults>'
    '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/><w:qFormat/></w:style>'
    + style("Title", "Title", 40) + style("Heading1", "heading 1", 32) + style("Heading2", "heading 2", 26)
    + style("Heading3", "heading 3", 23) +
    '<w:style w:type="paragraph" w:styleId="ListBullet"><w:name w:val="List Bullet"/><w:basedOn w:val="Normal"/>'
    '<w:pPr><w:spacing w:after="60"/><w:ind w:left="360" w:hanging="360"/></w:pPr></w:style>'
    '</w:styles>')

HEADING = re.compile(r"^(#{1,3})\s+(.*)$")
BULLET = re.compile(r"^\s*(?:[-*•]|\d+[.)])\s+(.*)$")
BOLD = re.compile(r"\*\*(.+?)\*\*")


def runs(text):
    """Word runs for one line, with **bold** parts bold."""
    out, last = [], 0
    for match in BOLD.finditer(text):
        out.append((text[last:match.start()], False))
        out.append((match.group(1), True))
        last = match.end()
    out.append((text[last:], False))
    return "".join(f'<w:r>{"<w:rPr><w:b/></w:rPr>" if bold else ""}<w:t xml:space="preserve">{escape(clean(part))}</w:t></w:r>'
                   for part, bold in out if part)


def clean(text):
    """Drop characters XML can't hold."""
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", text)


def paragraph(text, style_id=None, prefix=""):
    props = f'<w:pPr><w:pStyle w:val="{style_id}"/></w:pPr>' if style_id else ""
    return f"<w:p>{props}{runs(prefix + text)}</w:p>"


def docx_bytes(text):
    """A real Word document holding `text`. Markdown-style # headings, - bullets and **bold** are kept."""
    body, first = [], True
    for line in text.replace("\r\n", "\n").split("\n"):
        heading, bullet = HEADING.match(line), BULLET.match(line)
        if heading:
            level = len(heading.group(1))
            body.append(paragraph(heading.group(2).strip(), "Title" if level == 1 and first else f"Heading{level}"))
        elif bullet:
            body.append(paragraph(bullet.group(1), "ListBullet", "• "))
        else:
            body.append(paragraph(line))
        first = first and not line.strip()
    document = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document {W}><w:body>'
                + "".join(body) + '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1440" w:right="1440" '
                'w:bottom="1440" w:left="1440" w:header="708" w:footer="708" w:gutter="0"/></w:sectPr></w:body></w:document>')
    from io import BytesIO
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as package:
        package.writestr("[Content_Types].xml", CONTENT_TYPES)
        package.writestr("_rels/.rels", RELS)
        package.writestr("word/_rels/document.xml.rels", DOC_RELS)
        package.writestr("word/document.xml", document)
        package.writestr("word/styles.xml", STYLES)
    return buffer.getvalue()


def docx_text(path):
    """The plain text of a .docx, one line per paragraph (bullets keep their •)."""
    from xml.etree import ElementTree
    ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    with zipfile.ZipFile(path) as package:
        root = ElementTree.fromstring(package.read("word/document.xml"))
    return "\n".join("".join(t.text or "" for t in p.iter(ns + "t")) for p in root.iter(ns + "p"))
