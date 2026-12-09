"""Resolve the recipient and content of a single personal message request."""
import re
from urllib.parse import urlencode

ADDRESS = {
    "discord": re.compile(r"(?<!\w)[0-9]{15,20}(?!\w)"),
    "gmail": re.compile(r"(?<![\w.+%-])[\w.+%-]+@[\w-]+(?:\.[\w-]+)*\.[A-Za-z]{2,}"),
}


class Ready(dict):
    """A locally validated message, ready to submit to its connector."""


def gmail_url(state):
    return "https://mail.google.com/mail/?" + urlencode({
        "view": "cm", "fs": "1", "to": state["recipient"], "body": state["text"],
    })
