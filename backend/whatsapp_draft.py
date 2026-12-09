"""Validate WhatsApp draft details before opening an external link."""
import re
from urllib.parse import quote

PHONE = re.compile(r"(?<![\w+])(?:\+|00)[1-9](?:[ .()\-]*[0-9]){6,14}(?![ .()\-]*[0-9])")
PICK = re.compile(r"\b(?:picker|(?:choose|select|pick) (?:the |a |my )?(?:contact|recipient)(?: myself| manually| in whatsapp)?)\b", re.I)
# Calling codes for explicitly named numbering plans, keyed by country name or adjective.
COUNTRIES = {"india": "91", "indian": "91", "united states": "1", "american": "1", "usa": "1",
             "canada": "1", "canadian": "1", "united kingdom": "44", "british": "44", "uk": "44",
             "australia": "61", "australian": "61"}
COUNTRY = r"(?P<country>" + "|".join(COUNTRIES) + r")"


def named_calling_code(source, answers):
    phone = r"(?:phone(?:\s+number)?|mobile(?:\s+number)?|number|country\s+code)"
    codes = set()
    for evidence in [source, *answers]:
        if re.search(r"\b(?:not|isn't|isn’t|either|maybe)\b", evidence, re.I):
            return ""
        for pattern in (rf"\b{COUNTRY}\s+{phone}\b", rf"\b{phone}\s+(?:is\s+|from\s+|in\s+){COUNTRY}\b"):
            for match in re.finditer(pattern, evidence.casefold()):
                codes.add(COUNTRIES[match["country"]])
    for answer in answers:
        name = answer.strip(" .!?").casefold()
        if name in COUNTRIES:
            codes.add(COUNTRIES[name])
    return codes.pop() if len(codes) == 1 else ""


def digits(value):
    return re.sub(r"[^0-9]", "", value.removeprefix("00"))


def numbers(text):
    return {digits(match[0]) for match in PHONE.finditer(text)}


def quoted_body(text):
    quoted = re.search(r'(?:saying|message reads|message is|text is)\s*(?:[:,]\s*)?(?:"([^"]*)"|“([^“”]*)”)',
                       text, re.I | re.S)
    if quoted:
        return next(value for value in quoted.groups() if value is not None)
    match = re.search(r"""(?:saying|message reads|message is|text is)\s*(?:[:,]\s*)?(\S.*)$""", text, re.I | re.S)
    if match:
        value = match[1].strip()
        inner = value[:-1] if value[-1:] in ".,;" else value
        return inner[1:-1] if len(inner) >= 2 and inner[0] in '"“' and inner[-1] in '"”' else value
    quotes = re.findall(r'"([^"]+)"|“([^“”]+)”', text)
    return next((left or right for left, right in quotes), "") if len(quotes) == 1 else ""


def prepare(task, proposed):
    """Only user-supplied contact details and message text can populate a draft."""
    proposed = proposed if isinstance(proposed, dict) else {}
    explicit = quoted_body(task)
    body = explicit or proposed.get("text")
    body = body.strip() if isinstance(body, str) else ""
    if not body or body not in task or len(body) > 4000:
        body = ""
    # Only look for the address outside the message itself.
    address_text = task.replace(body, "", 1) if body else task
    supplied = numbers(address_text)
    number = next(iter(supplied)) if len(supplied) == 1 else ""
    local = ""
    if not supplied:
        candidates = re.findall(r"(?<![\w+])(?:[0-9][ ()-]*){6,13}[0-9](?!\w)", address_text)
        if len(candidates) == 1:
            local = digits(candidates[0]) if not candidates[0].startswith("0") else ""
    return {"number": number, "local": local, "text": body, "picker": bool(PICK.search(address_text))}


def url(state):
    number, message = state.get("number"), state.get("text")
    if not isinstance(number, str) or not isinstance(message, str) or not 0 < len(message.strip()) <= 4000:
        return None
    if not re.fullmatch(r"[1-9][0-9]{6,14}", number) and not (number == "" and state.get("picker") is True):
        return None
    return "WhatsApp draft", f"https://wa.me/{number}?text={quote(message, safe='')}"
