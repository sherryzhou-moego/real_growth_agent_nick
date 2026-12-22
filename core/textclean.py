"""Clean one message before it is read for tags (docs/tag-change-plan.md, change C).

`clean_message(text)` returns what the person wrote: web code removed, a quoted old email removed,
signature lines such as "Sent from my iPhone" removed, runs of space made one. It may return "": the
message then counts as not written. A plain text message comes back as it was (spaces aside).

Called in `core.tags.thread`, so the tag list call, the tagger and the real past messages of the reply
call all get cleaned text. It comes before the mask and before the cut to a length. The snapshot is
never changed: cleaning happens when the text is read. No model, no network.
"""
import html
import re

# Blocks that hold no words of the writer: dropped whole.
_BLOCKS = re.compile(r"<(style|script|head|title)\b[^>]*>.*?</\1\s*>|<!--.*?-->", re.I | re.S)
# Where web code starts a quoted old email: everything from there on is dropped.
_HTML_QUOTE = re.compile(
    r"<blockquote\b|<div[^>]*\b(?:class|id)\s*=\s*[\"']?[^\"'>]*"
    r"(?:gmail_quote|gmail_extra|yahoo_quoted|moz-cite-prefix|divRplyFwdMsg|OutlookMessageHeader|appendonsend)", re.I)
_BREAK = re.compile(r"<br\b[^>]*>|</(?:p|div|tr|td|th|li|h[1-6]|table|ul|ol)\s*>", re.I)
_TAG = re.compile(r"</?[a-zA-Z][^<>]*>|<![^<>]*>")
_LOOKS_LIKE_WEB_CODE = re.compile(r"</?(?:html|body|div|p|br|span|table|td|tr|a|font|b|i|u|strong|em|img|style|head|meta|"
                                  r"blockquote|ul|ol|li|h[1-6])\b[^<>]*>|<!--|<!doctype", re.I)

# Quote markers in plain text. Everything from the first one on is dropped. The snapshot often holds an
# email as one long line, so a marker is looked for anywhere in the text, not only at the start of a line.
_WROTE = re.compile(r"\bwrote:", re.I)
_ON = re.compile(r"\bOn\s+(?:(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun|Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\b|\d)")
_DATED = re.compile(r"\b(?:19|20)\d\d\b|\b\d{1,2}:\d\d\b")
_ON_WINDOW = 300                                   # how far before "wrote:" its "On <date>" may start
_ORIGINAL = re.compile(r"-{2,}\s*(?:Original|Forwarded)\s+Message\s*-{2,}|\bBegin forwarded message:", re.I)
_HEADERS = re.compile(r"\bFrom:[^\n]{0,200}?(?:\n[^\n]{0,200}?){0,3}?\b(?:Sent|Date):[^\n]{0,200}?(?:\n[^\n]{0,200}?){0,3}?"
                      r"\b(?:To|Subject):")
_QUOTED_LINE = re.compile(r"^[ \t]*>", re.M)
_LINK = re.compile(r"<(?:https?://|mailto:|tel:)[^<>\s]*>", re.I)      # a link target a mail program wrote out

_SIGNATURE = re.compile(
    r"\bSent from my (?:iPhone|iPad|Android\w*|Galaxy\w*|Samsung\w*|Pixel\w*|phone|mobile(?: device)?|"
    r"(?:Verizon|T-Mobile|AT&T|Sprint)[^.\n]{0,60})"
    r"|\bGet Outlook for (?:iOS|Android|Mac)\b"
    r"|\bSent from (?:Yahoo Mail|AOL|Mail for Windows|Gmail Mobile|Proton ?Mail)(?: (?:for|on) \w+)?"
    r"|^[ \t]*Sent (?:from|via|with) (?:my |the )?[^\n]{0,60}$", re.I | re.M)
_SPACES = re.compile(r"[ \t\u00a0\u200b\u200c\u200d\ufeff]+")
_BLANK_LINES = re.compile(r"\n{2,}")


def _squeeze(text: str) -> str:
    """Runs of spaces become one, runs of blank lines one line break; no space at either end."""
    lines = [_SPACES.sub(" ", line).strip() for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    return _BLANK_LINES.sub("\n", "\n".join(lines)).strip()


def _from_web_code(text: str) -> str:
    text = _BLOCKS.sub(" ", text)
    quote = _HTML_QUOTE.search(text)
    if quote:
        text = text[:quote.start()]
    text = _BREAK.sub("\n", text)
    return _TAG.sub("", text)


def _quote_start(text: str):
    """Where the quoted old email starts, or None."""
    starts = [m.start() for m in (p.search(text) for p in (_ORIGINAL, _HEADERS, _QUOTED_LINE)) if m]
    for wrote in _WROTE.finditer(text):              # "On Mon, Dec 1, 2026 at 3:04 PM Someone <...> wrote:"
        lo = max(0, wrote.start() - _ON_WINDOW)
        ons = [m.start() for m in _ON.finditer(text, lo, wrote.start())]
        if ons and _DATED.search(text, ons[-1], wrote.start()):      # a year or a time: not the writer's own "On Tuesday I wrote:"
            starts.append(ons[-1])
            break
    return min(starts, default=None)


def clean_message(text) -> str:
    """The message as the person wrote it. "" when nothing of theirs is left."""
    text = text or ""
    if _LOOKS_LIKE_WEB_CODE.search(text):
        text = _from_web_code(text)
    text = html.unescape(text)                       # &nbsp; &amp; &#39; and the like
    cut = _quote_start(text)
    if cut is not None:
        text = text[:cut]
    text = _SIGNATURE.sub("", _LINK.sub(" ", text))
    return _squeeze(text)


def was_cleaned(original, cleaned) -> bool:
    """True when cleaning removed something other than space."""
    return _squeeze(original or "") != cleaned
