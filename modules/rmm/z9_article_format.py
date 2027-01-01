"""Markdown as HTML for the knowledge base: articles that were written in it, and Markdown that somebody pastes into the editor.

Headings, lists in lists, tables, **bold**, *italic*, ~~struck~~, `code`, blocks between ``` lines, > quotes, --- lines and links. Everything
else, HTML too, is shown as it was written."""
from __future__ import annotations

import html
import re

_TOKEN = re.compile(r"`([^`\n]{1,2000})`|!?\[([^\[\]\n]{1,300})\]\(((?:https?://|mailto:)[^\s()<>\"]{1,1500})(?:\s+\"[^\"\n]{0,300}\")?\)"
                    r"|(https?://[^\s<>\"]{1,1500}[^\s<>\".,;:!?)\]}'*])", re.I)
_TOKEN_FILE = re.compile(_TOKEN.pattern + r"|\\([\\`*_{}\[\]()#+.!|>~-])|(<br\s*/?>)", re.I)
_BOLD = re.compile(r"\*\*(?=\S)([^\n]{1,1000}?)(?<=\S)\*\*|(?<!\w)__(?=\S)([^\n]{1,1000}?)(?<=\S)__(?!\w)")
_ITALIC = re.compile(r"(?<![\w*])\*(?=[^\s*])([^*\n]{1,1000}?)(?<=\S)\*(?![\w*])|(?<!\w)_(?=[^\s_])([^_\n]{1,1000}?)(?<=\S)_(?!\w)")
_STRUCK = re.compile(r"~~(?=\S)([^~\n]{1,1000}?)(?<=\S)~~")
_ITEM = re.compile(r"\s*(?:([-*+•])|(\d{1,3})[.)])\s+(\S.*)")
_HEAD = re.compile(r"\s{0,3}(#{1,6})\s+(\S.*)")
_DEPTH = 8  # lists in lists


def _inline(text: str, file: bool = False) -> str:
    out, at, kept = [], 0, []
    text = text.replace("\0", "")
    for m in (_TOKEN_FILE if file else _TOKEN).finditer(text):
        if m[1] is not None:
            kept.append(f"<code>{html.escape(m[1])}</code>")
        elif file and m[5]:
            kept.append(html.escape(m[5]))
        elif file and m[6]:
            kept.append("<br>")
        else:
            url = html.escape(m[3] or m[4])
            kept.append(f'<a href="{url}" target="_blank" rel="noopener noreferrer">{html.escape(m[2] or m[4])}</a>')
        out += [html.escape(text[at:m.start()]), f"\0{len(kept) - 1}\0"]
        at = m.end()
    line = "".join(out) + html.escape(text[at:])
    line = _BOLD.sub(lambda m: f"<b>{m[1] or m[2]}</b>", line)
    line = _ITALIC.sub(lambda m: f"<i>{m[1] or m[2]}</i>", line)
    line = _STRUCK.sub(r"<s>\1</s>", line)
    return re.sub("\0(\\d+)\0", lambda m: kept[int(m[1])], line)


def _cells(line: str) -> list[str]:
    line = line.strip().removeprefix("|")
    if line.endswith("|") and not line.endswith("\\|"):
        line = line[:-1]
    return [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", line)]


def _is_rule(line: str) -> bool:
    """The line between the head of a table and its rows."""
    return "-" in line and "|" in line and not line.strip(" \t|:-")


def to_html(text: object, file: bool = False) -> str:
    """file: read it as other programs read a Markdown file. There a line goes on in the next one, and a backslash takes the meaning from a
    sign. In an article a line ends where it was ended, and a backslash belongs to a path."""
    out: list[str] = []
    lines: list[tuple[str, bool]] = []  # of the paragraph, quote or item that is open, and whether the next one begins a new line
    lists: list[tuple[str, int]] = []  # the open lists: tag and indent
    kind = ""  # "p", "blockquote" or "list"

    def flush() -> str:
        parts: list[str] = []
        ended = True
        for line, ends in lines:
            if ended:
                parts.append(line)
            else:
                parts[-1] += " " + line
            ended = ends
        lines.clear()
        return "<br>".join(_inline(p, file) for p in parts)

    def add(line: str) -> None:
        ends = not file or line.endswith(("  ", "\\"))
        lines.append((line.rstrip().removesuffix("\\") if file else line.strip(), ends))

    def end_list() -> None:
        out.append(f"{flush()}</li></{lists.pop()[0]}>")

    def close() -> None:
        nonlocal kind
        while lists:
            end_list()
        if kind in ("p", "blockquote"):
            out.append(f"<{kind}>{flush()}</{kind}>")
        kind = ""

    rows = str(text or "").replace("\0", "").replace("\r\n", "\n").split("\n")
    at = 0
    while at < len(rows):
        line = rows[at]
        at += 1
        if line.strip().startswith("```"):
            close()
            code, indent = [], len(line) - len(line.lstrip())
            while at < len(rows) and not rows[at].strip().startswith("```"):
                code.append(rows[at][indent:] if not rows[at][:indent].strip() else rows[at])
                at += 1
            at += 1
            out.append(f"<pre>{html.escape(chr(10).join(code))}</pre>")
            continue
        if not line.strip():
            if kind in ("p", "blockquote"):  # a list goes on after an empty line
                close()
            elif lines:
                lines[-1] = (lines[-1][0], True)
            continue
        head, item = _HEAD.fullmatch(line), _ITEM.fullmatch(line)
        if head:
            close()
            tag = "h3" if len(head[1]) == 1 else "h4"
            out.append(f"<{tag}>{_inline(head[2].rstrip('# ') or head[2], file)}</{tag}>")
        elif re.fullmatch(r"\s*([-*_])(\s*\1){2,}\s*", line):
            close()
            out.append("<hr>")
        elif "|" in line and at < len(rows) and _is_rule(rows[at]):
            close()
            names = _cells(line)
            at += 1
            out.append(f"<table><thead><tr>{''.join(f'<th>{_inline(c, file)}</th>' for c in names)}</tr></thead><tbody>")
            while at < len(rows) and "|" in rows[at]:
                cells = (_cells(rows[at]) + [""] * len(names))[:len(names)]
                out.append(f"<tr>{''.join(f'<td>{_inline(c, file)}</td>' for c in cells)}</tr>")
                at += 1
            out.append("</tbody></table>")
        elif item:
            wide = line.expandtabs(4)
            indent, tag = len(wide) - len(wide.lstrip()), "ul" if item[1] else "ol"
            if kind != "list":
                close()
                kind = "list"
            while len(lists) > 1 and indent < lists[-1][1]:
                end_list()
            deeper = bool(lists) and indent >= lists[-1][1] + 2 and len(lists) < _DEPTH
            if lists and not deeper and lists[-1][0] != tag:
                end_list()
                deeper = True
            if lists and not deeper:
                out.append(f"{flush()}</li><li>")
            else:
                start = int(item[2] or 1)
                out.append(flush() + (f'<ol start="{start}">' if tag == "ol" and start != 1 else f"<{tag}>") + "<li>")
                lists.append((tag, indent))
            box = re.match(r"\[([ xX])\]\s+", item[3]) if item[1] else None
            add(f"{'☐' if box[1] == ' ' else '☑'} {item[3][box.end():]}" if box else item[3])
        elif kind == "list" and line[:1] in " \t":  # more of the item
            add(line.lstrip())
        else:
            quote = re.match(r"\s{0,3}>\s?", line)
            tag = "blockquote" if quote else "p"
            if kind != tag:
                close()
                kind = tag
            add(line[quote.end():] if quote else line.lstrip())
    close()
    return "".join(out)


def from_file(text: object) -> str:
    """The text of a Markdown file as HTML, without the settings that some programs write on top of it."""
    return to_html(re.sub(r"\A\ufeff?(?:---\n(?:[\w-]+:[^\n]*\n|[ \t-][^\n]*\n)*---\n)?", "", str(text or "").replace("\r\n", "\n")), file=True)
