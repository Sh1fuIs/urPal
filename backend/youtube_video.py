"""Resolve video requests against an all-time chart or a scoped YouTube search."""
import base64
import json
import re
from html import unescape
from urllib.error import HTTPError
from urllib.parse import quote, unquote, urlencode, urlsplit
from urllib.request import Request, urlopen

CHART_URL = "https://www.mostviewedyoutube.com/"
WINDOWS = {"any": (0, ""), "today": (2, "Today"), "week": (3, "This week"),
           "month": (4, "This month"), "year": (5, "This year")}
WINDOW_WORDS = {
    "any": r"all[- ]time|ever|in (?:youtube(?:'s)? )?history|of (?:all )?time",
    "today": r"today(?:'s)?|past 24 hours|last 24 hours",
    "week": r"this week|past (?:week|7 days)|last 7 days",
    "month": r"this month", "year": r"this year",
}
RANK = re.compile(r"\b(?:most[- ](?:viewed|watched)|(?:most|highest(?: number of)?) views|highest view count)\b")
UNSUPPORTED_DATE = re.compile(
    r"\b(?:yesterday|tomorrow|last|past|since|between|before|after|during|previous|calendar|"
    r"(?:19|20)\d{2}|(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]* \d+|"
    r"\d+ (?:hours?|days?|weeks?|months?|years?)|this (?:morning|afternoon|quarter|decade)|"
    r"(?:on|in|from) (?:monday|tuesday|wednesday|thursday|friday|saturday|sunday))\b")
GAINED = re.compile(r"\b(?:gained|earned|received|accumulated|added|got|racked up|collected)\b.{0,65}\bviews\b|\bviews (?:gained|earned|received|accumulated|added|in the last)\b")
INITIAL_DATA = re.compile(
    r"""(?:\bytInitialData\b|window\s*\[\s*['"]ytInitialData['"]\s*\])\s*=\s*(?=\{)|"""
    r"""<script\b[^>]*\bid=['"]ytInitialData['"][^>]*>\s*(?=\{)""")
VIDEO_ID = re.compile(r"[A-Za-z0-9_-]{11}")
CHANNEL_ID = re.compile(r"UC[A-Za-z0-9_-]{22}")
RECENCY = re.compile(r"\b(?:latest|newest|most[- ]recent|last[- ]uploaded)\b", re.I)
VIEW_COUNT = re.compile(r"([\d,]+(?:\.\d+)?)\s*(thousand|million|billion|k|m|b)? views?", re.I)
SCALE = {"": 1, "thousand": 1000, "k": 1000, "million": 1000000, "m": 1000000,
         "billion": 1000000000, "b": 1000000000}
CORRECTIONS = {"seach": "search", "viwed": "viewed", "viewd": "viewed", "veiwed": "viewed",
               "todat": "today", "thr": "the"}


class LookupFailed(Exception):
    pass


class MissingSearchData(LookupFailed):
    pass


def clean(text):
    text = text.casefold().replace("’", "'")
    return re.sub(r"\b\w+\b", lambda word: CORRECTIONS.get(word[0], word[0]), text)


def valid(options):
    if not isinstance(options, dict):
        return False
    query = options.get("query")
    return (isinstance(query, str) and len(query) <= 512
            and options.get("sort") in ("views", "relevance")
            and isinstance(options.get("upload_window"), str) and options["upload_window"] in WINDOWS
            and (bool(query.strip()) or options["sort"] == "views"))


def requested_window(text):
    """Ground an upload window in the user's words before accepting a ranked plan."""
    windows = []
    remaining = text
    excluded = []
    for window, pattern in WINDOW_WORDS.items():
        remaining, count = re.subn(r"\bnot (?:just )?(?:" + pattern + r")\b", " ", remaining)
        if count:
            excluded.append(window)
        remaining, count = re.subn(r"\b(?:" + pattern + r")\b", " ", remaining)
        if count:
            windows.append(window)
    if len(windows) > 1 or excluded and (not windows or windows[0] in excluded):
        raise LookupFailed("This video lookup contains multiple time ranges. urPal needs a separate lookup for each range.")
    if GAINED.search(text) and (windows != ["any"]):
        raise LookupFailed("YouTube search reports lifetime views for each upload. urPal has no source for views gained within that period.")
    if UNSUPPORTED_DATE.search(remaining):
        raise LookupFailed("urPal cannot verify that date range with the available YouTube filters.")
    return windows[0] if windows else "any"


def request_parts(prompt):
    """Split independent instructions without splitting quoted text or playback references."""
    separator = r'[.!?;]\s+(?=[A-Za-z])|(?:,\s*|\s+)(?:and then|then|and)\s+(?=(?:find|look|search|open|send|text|email|draft|play|show)\b)'
    clauses = []
    start = 0
    for match in re.finditer(r'"[^"]*"|“[^”]*”|' + separator, prompt, re.I):
        if match[0].startswith(('"', '“')):
            continue
        clause = prompt[start:match.start()].strip()
        tail = prompt[match.end():]
        # A trailing instruction to play the selected result belongs to its lookup.
        if re.match(r"(?:play|find|show) (?:it|that|the one|the (?:top|first) result)\b", tail, re.I):
            continue
        if re.fullmatch(r"(?:please )?open (?:yt|youtube)", clause, re.I):
            continue
        clauses.append(clause)
        start = match.end()
    clauses.append(prompt[start:].strip())
    return clauses


def lookup_clauses(prompt):
    result = []
    for clause in request_parts(prompt):
        header = clean(re.sub(r'"[^"]*"|“[^“”]*”', ' ', clause))
        if re.match(r"^(?:please )?(?:send|text|email|draft|message|dm)\b", header):
            continue
        if RANK.search(header) or re.search(r"\b(?:youtube|yt|video|uploads?)\b", header):
            result.append(clause)
    return result


def bind_clause(clauses, options):
    if len(clauses) == 1:
        return clauses[0]
    source = options.get("source") if isinstance(options, dict) else None
    if isinstance(source, str) and source.strip():
        matches = [clause for clause in clauses if source.strip().rstrip(".!?") in clause]
        if len(matches) == 1:
            return matches[0]
    raise LookupFailed("urPal could not match the proposed video lookup to one instruction in your request.")


def check_scope(options, source):
    """Reject a conflicting explicit constraint so Gemini can revise its lookup."""
    if not valid(options):
        raise LookupFailed("Unsupported video topic, sort or upload period.")
    text = clean(source)
    if RECENCY.search(text) and not RANK.search(text):
        raise LookupFailed("Search relevance and view counts cannot verify the newest upload. Use the creator's channel_latest lookup.")
    if options["sort"] == "views" or RANK.search(text):
        window = requested_window(text)
        explicit = any(re.search(r"\b(?:" + expr + r")\b", text) for expr in WINDOW_WORDS.values())
        if ((explicit or RANK.search(text)) and options["upload_window"] != window
                or RANK.search(text) and options["sort"] != "views"):
            raise LookupFailed("The proposed video filters conflict with the requested ranking or time period.")
        for expr in WINDOW_WORDS.values():
            pattern = r"\b(?:" + expr + r")\b"
            if re.search(pattern, clean(options["query"])) and not re.search(pattern, text):
                raise LookupFailed("The proposed topic introduces a time restriction absent from the request.")


def is_chart(options):
    return options["sort"] == "views" and options["upload_window"] == "any" and not options["query"].strip()


def description(options):
    if is_chart(options):
        return "Checking the worldwide all-time video chart at MostViewedYouTube.com"
    window = WINDOWS[options["upload_window"]][1]
    window = f"Uploaded {window.lower()}" if window else "All time"
    topic = options["query"].strip() or "All topics"
    if options["sort"] == "views":
        return f"{window} · {topic} · Comparing displayed view counts among the returned YouTube videos"
    return f"{window} · Searching YouTube for {topic}"


def search_url(options):
    date_code = WINDOWS[options["upload_window"]][0]
    filters = (bytes([8, date_code]) if date_code else b"") + b"\x10\x01"
    sort = b"\x08\x03" if options["sort"] == "views" else b""
    encoded = base64.b64encode(sort + bytes([18, len(filters)]) + filters).decode("ascii")
    return "https://www.youtube.com/results?" + urlencode({"search_query": options["query"].strip() or "*", "sp": encoded, "hl": "en"})


def watch_link(ident):
    return "https://www.youtube.com/watch?" + urlencode({"v": ident, "autoplay": 1})


def channel_data(path):
    request = Request("https://www.youtube.com/" + path, headers={"User-Agent": "Mozilla/5.0",
                                                                "Accept-Language": "en-US,en;q=0.9"})
    try:
        with urlopen(request, timeout=15) as response:
            page = response.read(8 * 1024 * 1024).decode("utf-8", "replace")
        match = INITIAL_DATA.search(page)
        if match:
            return json.JSONDecoder().raw_decode(page[match.end():].lstrip())[0]
    except (OSError, ValueError) as error:
        raise LookupFailed(f"Could not read the YouTube channel data ({error}).") from None
    raise LookupFailed("YouTube did not return readable channel data.")


def channel_name(name):
    return "".join(name.casefold().split())


def channel_matches(name):
    page = channel_data("results?" + urlencode({"search_query": name, "sp": "EgIQAg==", "hl": "en"}))
    primary = page.get("contents", {}).get("twoColumnSearchResultsRenderer", {}).get("primaryContents", {})
    matches = {}
    suggestions = []
    top_id = None
    for group in primary.get("sectionListRenderer", {}).get("contents", []):
        for row in group.get("itemSectionRenderer", {}).get("contents", []):
            channel = row.get("channelRenderer", {})
            title = channel.get("title", {}).get("simpleText", "")
            ident = channel.get("channelId", "")
            if not CHANNEL_ID.fullmatch(ident):
                continue
            if top_id is None:
                top_id = ident
            handle = channel.get("subscriberCountText", {}).get("simpleText", "")
            if title and handle.startswith("@"):
                suggestions.append({"title": title, "handle": handle, "id": ident})
            if channel_name(title) == channel_name(name) or (name.startswith("@") and handle.casefold() == name.casefold()):
                matches[ident] = any("VERIFIED" in b.get("metadataBadgeRenderer", {}).get("style", "")
                                     for b in channel.get("ownerBadges", []))
    return top_id, matches, suggestions


def resolve_channel(name, prefer_top_verified=False, require_top=False, prefer_top=False):
    """The channel meant by `name`. With prefer_top, YouTube's own first result wins when its name is exactly the
    one asked for: what a person searching YouTube would click."""
    top_id, matches, suggestions = channel_matches(name)
    verified = [ident for ident, badge in matches.items() if badge]
    if prefer_top_verified and top_id in verified:
        return top_id
    if prefer_top and top_id in matches:
        return top_id
    candidates = verified or list(matches)
    if len(candidates) != 1 or (require_top and candidates[0] != top_id):
        choices = ", ".join(f"{c['title']} ({c['handle']})" for c in suggestions[:5])
        raise LookupFailed("YouTube could not identify one exact channel. " +
                           ("Search results: " + choices + ". If the request doesn't clearly say which one, ask the user to choose from these (name and @handle) instead of guessing." if choices else
                            "Ask for another detail about the channel."))
    return candidates[0]


def latest_upload(creator, cached_id=None):
    handle = creator.startswith("@") and cached_id is None
    if cached_id is not None:
        if not CHANNEL_ID.fullmatch(cached_id):
            raise LookupFailed("The saved YouTube channel ID is invalid.")
        ident = cached_id
        path = "channel/" + ident
    elif handle:
        if not re.fullmatch(r"@[\w.-]{1,100}", creator):
            raise LookupFailed("Use the creator's exact YouTube @handle.")
        path = quote(creator, safe="@")
    else:
        # Search YouTube like a person: its first result wins when the name matches exactly (CORE for "core").
        ident = resolve_channel(creator, prefer_top=True)
        path = "channel/" + ident
    page = channel_data(path + "/videos?hl=en")
    meta = page.get("metadata", {}).get("channelMetadataRenderer", {})
    actual_id = meta.get("externalId", "")
    actual_handle = unquote(urlsplit(meta.get("vanityChannelUrl", "")).path).strip("/")
    if not CHANNEL_ID.fullmatch(actual_id) or (actual_handle.casefold() != creator.casefold() if handle else actual_id != ident):
        raise LookupFailed("YouTube did not confirm the requested channel identity.")
    tabs = page.get("contents", {}).get("twoColumnBrowseResultsRenderer", {}).get("tabs", [])
    for tab in tabs:
        tab = tab.get("tabRenderer", {})
        if not tab.get("selected") or tab.get("title") != "Videos":
            continue
        grid = tab.get("content", {}).get("richGridRenderer", {})
        header = grid.get("header", {})
        chips = [entry.get("chipViewModel", {}) for entry in header.get("chipBarViewModel", {}).get("chips", [])]
        latest = any(c.get("selected") is True and c.get("text") == "Latest" for c in chips)
        legacy = header.get("feedFilterChipBarRenderer", {}).get("contents", [])
        for entry in legacy:
            chip = entry.get("chipCloudChipRenderer", {})
            label = chip.get("text", {})
            latest |= chip.get("isSelected") is True and (label.get("simpleText") or
                       "".join(r.get("text", "") for r in label.get("runs", []))) == "Latest"
        if latest:
            first = next((r["richItemRenderer"].get("content", {}) for r in grid.get("contents", [])
                          if "richItemRenderer" in r), {})
            video_id, title, _ = video_card(first)
            if title and VIDEO_ID.fullmatch(video_id or ""):
                return title, watch_link(video_id), meta.get("title") or creator, actual_id
    raise LookupFailed("YouTube did not confirm the first video in the channel's Latest ordering.")


def chart_leader(page):
    title = re.search(r"<title[^>]*>([^<]+)</title>", page, re.I)
    if title and "most viewed youtube videos of all time" in title[1].casefold():
        row = re.search(r'<tr\b[^>]*\bdata-video-id="([A-Za-z0-9_-]{11})"[^>]*>(.*?)</tr>', page, re.S | re.I)
        if row:
            cells = dict(re.findall(r'<td class="(position|title|views)">([^<]*)</td>', row[2], re.I))
            name = unescape(cells.get("title", "")).strip()
            views = cells.get("views", "").strip()
            if cells.get("position", "").strip() == "1" and name and re.fullmatch(r"[\d,]+", views):
                return name, views + " views on the chart", watch_link(row[1])
    raise LookupFailed("urPal could not verify the number-one entry on the worldwide all-time chart.")


def verify_filters(data, options):
    header = data["header"]["searchHeaderRenderer"]["searchFilterButton"]["buttonRenderer"]
    groups = header["command"]["openPopupAction"]["popup"]["searchFilterOptionsDialogRenderer"]["groups"]
    selected = {}
    for entry in groups:
        group = entry["searchFilterGroupRenderer"]
        selected[group["title"]["simpleText"]] = {
            item["searchFilterRenderer"]["label"]["simpleText"] for item in group["filters"]
            if item.get("searchFilterRenderer", {}).get("status") == "FILTER_STATUS_SELECTED"}
    window = WINDOWS[options["upload_window"]][1]
    if (selected.get("Upload date") != ({window} if window else set())
            or selected.get("Type") != {"Videos"}
            or options["sort"] == "views" and not ({"Popularity", "View count"} & selected.get("Prioritize", set()))):
        raise LookupFailed("YouTube did not confirm the requested filters. urPal stopped the lookup.")


def view_label(metadata):
    if isinstance(metadata, dict):
        for key in ("accessibilityLabel", "content"):
            label = metadata.get(key)
            if isinstance(label, str) and VIEW_COUNT.fullmatch(label):
                return label
        children = metadata.values()
    elif isinstance(metadata, list):
        children = metadata
    else:
        return ""
    return next((label for child in children if (label := view_label(child))), "")


def video_card(row):
    if "videoRenderer" in row:
        video = row["videoRenderer"]
        title = video.get("title", {})
        name = title.get("simpleText") or "".join(run.get("text", "") for run in title.get("runs", []))
        return video.get("videoId", ""), name, video.get("viewCountText", {}).get("simpleText", "")
    card = row.get("lockupViewModel", {})
    if card.get("contentType") == "LOCKUP_CONTENT_TYPE_VIDEO":
        metadata = card.get("metadata", {}).get("lockupMetadataViewModel", {})
        return card.get("contentId", ""), metadata.get("title", {}).get("content", ""), view_label(metadata.get("metadata"))
    return "", "", ""


def select_video(page, options=None):
    match = INITIAL_DATA.search(page)
    if not match:
        raise MissingSearchData("YouTube did not return readable search data for the requested filters.")
    try:
        data, _ = json.JSONDecoder().raw_decode(page[match.end():].lstrip())
        ranked = options and options["sort"] == "views"
        if ranked or (options and options["upload_window"] != "any"):
            verify_filters(data, options)
        groups = data["contents"]["twoColumnSearchResultsRenderer"]["primaryContents"]["sectionListRenderer"]["contents"]
        best = None
        for group in groups:
            for row in group.get("itemSectionRenderer", {}).get("contents", []):
                ident, name, views = video_card(row)
                if not VIDEO_ID.fullmatch(ident) or not name.strip():
                    continue
                result = (name.strip(), views, watch_link(ident))
                if not ranked:
                    return result
                count = VIEW_COUNT.fullmatch(views)
                if count:
                    n = float(count[1].replace(",", "")) * SCALE[(count[2] or "").lower()]
                    if best is None or n > best[0]:
                        best = (n, result)
        if best:
            return best[1]
    except (AttributeError, KeyError, TypeError, ValueError):
        pass
    raise LookupFailed("YouTube returned no verifiable video result for the requested search and filters.")


def lookup(options):
    if not valid(options):
        raise LookupFailed("Invalid video lookup options.")
    chart = is_chart(options)
    request = Request(CHART_URL if chart else search_url(options),
                      headers={"User-Agent": "Mozilla/5.0", "Accept-Language": "en-US,en;q=0.9"})
    for attempt in range(2):
        try:
            with urlopen(request, timeout=18) as response:
                page = response.read(8 * 1024 * 1024).decode("utf-8", errors="replace")
        except OSError as error:
            source = "the worldwide all-time chart" if chart else "YouTube"
            reason = f"HTTP {error.code}" if isinstance(error, HTTPError) else getattr(error, "reason", error)
            raise LookupFailed(f"Could not reach {source} ({reason}).") from None
        if chart:
            return chart_leader(page)
        try:
            return select_video(page, options)
        except MissingSearchData:
            # Some public HTML responses omit the results payload. Repeat the same
            # read once, keeping both the query and every requested filter intact.
            if attempt:
                raise
