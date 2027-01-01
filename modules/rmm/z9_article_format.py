"""The text of a knowledge base article as HTML: a small part of Markdown, for the page, the customer portal and the answer of a ticket.

Headings, lists, **bold**, *italic*, `code`, blocks between ``` lines, > quotes, --- lines and links to the web. Everything else, HTML too, is
shown as it was written."""
from __future__ import annotations

import html
import re

_TOKEN = re.compile(r"`([^`\n]{1,2000})`|\[([^\[\]\n]{1,300})\]\((https?://[^\s()<>\"]{1,1500})\)|(https?://[^\s<>\"]{1,1500}[^\s<>\".,;:!?)\]}'*])", re.I)
_BOLD = re.compile(r"\*\*(?=\S)([^\n]{1,1000}?)(?<=\S)\*\*")
_ITALIC = re.compile(r"(?<![\w*])\*(?=[^\s*])([^*\n]{1,1000}?)(?<=\S)\*(?![\w*])")
_ITEM = re.compile(r"\s*(?:([-*+•])|(\d{1,3})[.)])\s+(\S.*)")
_HEAD = re.compile(r"\s{0,3}(#{1,6})\s+(\S.*)")


def _inline(text: str) -> str:
    out, at, kept = [], 0, []
    for m in _TOKEN.finditer(text.replace("\0", "")):
        if m[1] is not None:
            kept.append(f"<code>{html.escape(m[1])}</code>")
        else:
            url = html.escape(m[3] or m[4])
            kept.append(f'<a href="{url}" target="_blank" rel="noopener noreferrer">{html.escape(m[2] or m[4])}</a>')
        out += [html.escape(text[at:m.start()]), f"\0{len(kept) - 1}\0"]
        at = m.end()
    line = "".join(out) + html.escape(text[at:])
    line = _ITALIC.sub(r"<i>\1</i>", _BOLD.sub(r"<b>\1</b>", line))
    return re.sub("\0(\\d+)\0", lambda m: kept[int(m[1])], line)


def to_html(text: object) -> str:
    out: list[str] = []
    lines: list[str] = []  # of the paragraph or quote that is open
    code: list[str] | None = None
    kind = ""  # "p", "blockquote", "ul" or "ol"

    def close() -> None:
        nonlocal kind
        if kind in ("p", "blockquote"):
            out.append(f"<{kind}>{'<br>'.join(lines)}</{kind}>")
        elif kind:
            out.append(f"</{kind}>")
        lines.clear()
        kind = ""

    for line in str(text or "").replace("\0", "").replace("\r\n", "\n").split("\n"):
        if line.strip().startswith("```"):
            if code is None:
                close()
                code = []
            else:
                out.append(f"<pre>{html.escape(chr(10).join(code))}</pre>")
                code = None
            continue
        if code is not None:
            code.append(line)
            continue
        if not line.strip():
            if kind in ("p", "blockquote"):  # a list goes on after an empty line
                close()
            continue
        head, item = _HEAD.fullmatch(line), _ITEM.fullmatch(line)
        if head:
            close()
            tag = "h3" if len(head[1]) == 1 else "h4"
            out.append(f"<{tag}>{_inline(head[2].rstrip('# ') or head[2])}</{tag}>")
        elif re.fullmatch(r"\s*([-*_])(\s*\1){2,}\s*", line):
            close()
            out.append("<hr>")
        elif item:
            tag = "ul" if item[1] else "ol"
            if kind != tag:
                close()
                kind = tag
                start = int(item[2] or 1)
                out.append(f'<ol start="{start}">' if tag == "ol" and start != 1 else f"<{tag}>")
            out.append(f"<li>{_inline(item[3])}</li>")
        else:
            quote = re.match(r"\s{0,3}>\s?", line)
            tag = "blockquote" if quote else "p"
            if kind != tag:
                close()
                kind = tag
            lines.append(_inline(line[quote.end():] if quote else line.strip()))
    if code is not None:
        out.append(f"<pre>{html.escape(chr(10).join(code))}</pre>")
    close()
    return "".join(out)
