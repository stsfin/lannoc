"""Text with formatting in tickets: what may stand in it, and the same text without formatting.

HTML comes from the editor of the page and from e-mails. Both are untrusted, so nothing of it is passed on: it is read, and only the tags and
attributes below are written anew. Scripts, styles and forms never get through. Pictures of the message itself go to whoever keeps them
(z9_ticket_pictures.py). The address of a picture on the internet stays as data-remote: the page loads it only when somebody asks.
"""
from __future__ import annotations

import base64
import binascii
import html
import re
from html.parser import HTMLParser
from typing import Any, Callable, NamedTuple

MAX_CHARS = 20_000  # of one text
_MAX_TAGS = 4_000
_MAX_DEPTH = 40
_BLOCKS = frozenset("p div h3 h4 blockquote pre ul ol li table tbody thead tr td th hr".split())
_KEPT = _BLOCKS | frozenset("b i u s a code span br img".split())
_VOID = frozenset(("br", "hr", "img"))
_AS = {"strong": "b", "em": "i", "del": "s", "strike": "s", "font": "span", "h1": "h3", "h2": "h3", "h5": "h4", "h6": "h4", "kbd": "code", "samp": "code", "tt": "code",
       **dict.fromkeys("section article header footer main center address figure figcaption dl dt dd caption tfoot".split(), "div")}
_HIDDEN = frozenset("style script head title svg math iframe object noscript template select textarea button audio video canvas".split())
_PLAIN = frozenset(("p", "div", "br", "span"))  # a text with nothing else is not worth keeping twice
# A new one of these ends the one that is still open, as HTML allows it to be left out.
_ENDS = {"li": ("li", ("ul", "ol")), "tr": ("tr", ("table",)), "td": ("td", ("tr", "table")), "th": ("td", ("tr", "table"))}
_QUOTE = re.compile(r"gmail_quote|moz-cite-prefix|yahoo_quoted|protonmail_quote|appendonsend|divRplyFwdMsg", re.I)  # how mail programs mark the older mail

Keep = Callable[[bytes], str]  # takes a picture and answers with the attribute that stands for it, or ""


class Shaped(NamedTuple):
    html: str
    text: str
    rich: bool  # more than lines of text
    used: frozenset[str]  # the Content-IDs of the pictures that are in it


def _link(raw: str) -> str:
    """The address of a link, or "" when it is not one to the web, a mail address or a phone number."""
    url = re.sub(r"[\x00-\x20\x7f\u200b\u202a-\u202e\u2066-\u2069]+", lambda m: "%20" if " " in m[0] else "", raw.strip())
    return url[:2000] if re.match(r"(https?://|mailto:|tel:)[^\s]", url, re.I) else ""


def _color(style: str) -> str:
    m = re.search(r"(?:^|;)\s*color\s*:\s*(#[0-9a-f]{6}\b|#[0-9a-f]{3}\b|rgb\(\s*\d{1,3}\s*,\s*\d{1,3}\s*,\s*\d{1,3}\s*\))", style, re.I)
    if not m:
        return ""
    value = m[1].lower()
    if value.startswith("rgb"):
        value = "#" + "".join(f"{min(255, int(x)):02x}" for x in re.findall(r"\d+", value))
    return value if len(value) == 7 else "#" + "".join(x * 2 for x in value[1:])


class _Writer(HTMLParser):
    def __init__(self, keep: Keep | None, cids: dict[str, bytes], chars: int | None, reply: bool, colors: bool, most: int) -> None:
        super().__init__(convert_charrefs=True)
        self.keep, self.cids, self.left, self.reply, self.colors = keep, cids, chars, reply, colors
        self.most, self.most_tags = most, _MAX_TAGS * max(1, most // MAX_CHARS)
        self.out: list[str] = []
        self.text: list[str] = []
        self.open: list[str] = []
        self.lists: list[int] = []  # the number of the last item, 0 for a list with dots
        self.links: list[tuple[str, int]] = []
        self.hidden = self.tags = self.size = 0
        self.rich = self.done = False
        self.used: set[str] = set()

    # --- tags
    def _close(self, tag: str) -> None:
        self.out.append(f"</{tag}>")
        if tag in ("ul", "ol") and self.lists:
            self.lists.pop()
        if tag == "a" and self.links:
            url, start = self.links.pop()
            shown = "".join(self.text[start:]).strip()
            if shown and url.lower().startswith("http") and shown.rstrip("/") not in (url.rstrip("/"), re.sub(r"^https?://", "", url).rstrip("/")):
                self.text.append(f" ({url})")
        if tag in _BLOCKS:
            self.text.append("\x02")

    def _close_to(self, tag: str, stop: tuple[str, ...] = ()) -> None:
        for i in range(len(self.open) - 1, -1, -1):
            if self.open[i] in stop:
                return
            if self.open[i] == tag or (tag == "td" and self.open[i] == "th"):
                while len(self.open) > i:
                    self._close(self.open.pop())
                return

    def handle_starttag(self, tag: str, attrs: Any) -> None:
        given = {k: v or "" for k, v in attrs}
        if self.reply and self.size and (_QUOTE.search(f"{given.get('class', '')} {given.get('id', '')}") or (tag == "blockquote" and given.get("type") == "cite")):
            self.done = True
        if tag in _HIDDEN:
            self.hidden += 1
        tag = _AS.get(tag, tag)
        if self.hidden or self.done or tag not in _KEPT:
            return
        self.tags += 1
        if self.tags > self.most_tags or (len(self.open) >= _MAX_DEPTH and tag not in _VOID):
            return
        if tag == "img":
            self._picture(given)
            return
        more = ""
        if tag == "a":
            url = _link(given.get("href", ""))
            if not url or "a" in self.open:
                return
            self.links.append((url, len(self.text)))
            more = f' href="{html.escape(url)}" target="_blank" rel="noopener noreferrer nofollow"'
        elif tag == "span":
            color = _color(f"color:{given['color']}" if given.get("color") else given.get("style", "")) if self.colors else ""
            if not color:
                return
            more = f' style="color:{color}"'
            self.rich = True
        elif tag in ("td", "th"):
            more = "".join(f' {k}="{int(given[k])}"' for k in ("colspan", "rowspan") if re.fullmatch(r"[1-9]\d?", given.get(k, "")))
        elif tag == "ol" and re.fullmatch(r"\d{1,4}", given.get("start", "")):
            more = f' start="{int(given["start"])}"'
        if tag in _ENDS:
            self._close_to(*_ENDS[tag])
        elif tag in _BLOCKS:
            self._close_to("p", tuple(_BLOCKS - {"p"}))
        if tag not in _PLAIN:
            self.rich = True
        if tag == "br":
            self.text.append("\n")
        elif tag in _BLOCKS:
            self.text.append("\x02")
        if tag in ("ul", "ol"):
            self.lists.append(int(given["start"]) if 'start="' in more else 1 if tag == "ol" else 0)
        elif tag == "li":
            number = self.lists[-1] if self.lists else 0
            self.text.append("\x03" * max(0, len(self.lists) - 1) + (f"{number}. " if number else "- "))
            if number:
                self.lists[-1] += 1
        elif tag in ("td", "th"):
            self.text.append(" ")
        self.out.append(f"<{tag}{more}>")
        if tag not in _VOID:
            self.open.append(tag)

    def handle_startendtag(self, tag: str, attrs: Any) -> None:
        if tag not in _HIDDEN:  # <svg/> has no end to wait for
            self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag: str) -> None:
        if tag in _HIDDEN:
            self.hidden = max(0, self.hidden - 1)
            return
        tag = _AS.get(tag, tag)
        if not self.hidden and not self.done and tag not in _VOID and tag in self.open:
            self._close_to(tag, ("table",) if tag not in ("table",) else ())

    def handle_data(self, data: str) -> None:
        if self.hidden or self.done:
            return
        data = re.sub(r"[\x00-\x08\x0b-\x1f\x7f\u200b\u202a-\u202e\u2066-\u2069]", "", data)
        shown = data if "pre" in self.open else re.sub(r"[ \t\r\n\f]+", " ", data)
        if self.left is not None:
            count = len(re.sub(r"\s", "", shown))
            if count > self.left:
                seen = 0
                for i, c in enumerate(shown):
                    seen += not c.isspace()
                    if seen > self.left:
                        shown = shown[:i]
                        break
                self.done = True
            self.left -= min(count, self.left)
        if self.size + len(shown) > self.most:
            shown, self.done = shown[: self.most - self.size] + "…", True
        self.size += len(shown)
        self.out.append(html.escape(shown, quote=False))
        self.text.append(shown if "pre" in self.open else shown.replace("\xa0", " "))

    # --- pictures
    def _picture(self, given: dict[str, str]) -> None:
        src, size = given.get("src", "").strip(), {k: int(m[1]) for k in ("width", "height") if (m := re.match(r"(\d{1,4})(?:px)?$", given.get(k, "").strip()))}
        if any(x <= 2 for x in size.values()):  # nothing to see: it tells somebody that the mail was opened
            return
        name = ""
        known, remote = given.get("data-pic", ""), given.get("data-remote", "") or src
        if re.fullmatch(r"[0-9a-f]{32}\.(png|jpg|gif|webp)|kbi_[0-9a-f]{8,16}", known):
            name = f'data-pic="{known}"'
        elif src[:4].lower() == "cid:":
            cid = src[4:].strip("<>")
            raw = self.cids.get(cid)
            name = self.keep(raw) if raw and self.keep else ""
            if name:
                self.used.add(cid)
        elif src[:5].lower() == "data:":
            try:
                raw = base64.b64decode(src.partition(";base64,")[2], validate=True)
            except (binascii.Error, ValueError):
                raw = b""
            name = self.keep(raw) if self.keep else ""
        elif re.match(r"https?://", remote, re.I) and _link(remote):
            name = f'data-remote="{html.escape(_link(remote))}"'
        if not name:
            return
        alt = " ".join(given.get("alt", "").split())[:120]
        width = f' width="{size["width"]}"' if 0 < size.get("width", 0) <= 2000 else ""
        self.out.append(f'<img {name} alt="{html.escape(alt)}"{width}>')
        self.text.append(f"[{alt}]" if alt else "")
        self.rich = True

    def shaped(self) -> Shaped:
        while self.open:
            self._close(self.open.pop())
        text = re.sub(r"[ \t]*\x02[ \t]*", "\x02", "".join(self.text))
        text = re.sub(r"\n?\x02+", "\n", text).replace("\x03", "  ")  # blocks begin a line of their own, one line and not two
        text = re.sub(r"\n{3,}", "\n\n", re.sub(r"[ \t]+\n", "\n", text)).strip("\n ")
        return Shaped("".join(self.out).strip(), text, self.rich, frozenset(self.used))


def shape(source: Any, *, keep: Keep | None = None, cids: dict[str, bytes] | None = None, chars: int | None = None, reply: bool = False, colors: bool = False,
          most: int = MAX_CHARS) -> Shaped:
    """chars: stop after so many characters, not counting spaces. reply: stop where the mail program puts the older mail."""
    writer = _Writer(keep, cids or {}, chars, reply, colors, most)
    writer.feed(str(source or ""))
    writer.close()
    return writer.shaped()


def from_text(text: str) -> str:
    """Plain text as HTML, with its lines and its web addresses."""
    def line(x: str) -> str:
        out, at = [], 0
        for m in re.finditer(r"https?://[^\s<>\"]+[^\s<>\".,;:!?)\]}']", x):
            url = html.escape(m[0])
            out += [html.escape(x[at:m.start()], quote=False), f'<a href="{url}">{url}</a>']
            at = m.end()
        return "".join(out) + html.escape(x[at:], quote=False)
    return "<br>".join(line(x) for x in str(text or "").split("\n"))
