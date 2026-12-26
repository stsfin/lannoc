"""Finds names that a script of the page uses but nothing declares, and odd brackets, for tests/test_page_inventory.py.

A browser reports such a name only when the line runs, often when somebody presses a button. That is the usual
fault after moving a function to another file: a helper or a variable stayed behind.

This is not a full JavaScript parser: it knows which block, function or loop a name is declared in, not the order of
the lines.

    py -3 tests/js_names.py [file ...]
"""
from __future__ import annotations

import re
import sys

KEYWORDS = set("""async await break case catch class const continue debugger default delete do else export extends false
finally for from function get if import in instanceof let new null of return set static super switch this throw true try
typeof var void while with yield undefined NaN Infinity arguments""".split())
# What the browser has.
BROWSER = set("""window document navigator location history screen console alert confirm prompt fetch performance crypto
localStorage sessionStorage indexedDB caches self globalThis top parent opener event name
setTimeout clearTimeout setInterval clearInterval requestAnimationFrame cancelAnimationFrame queueMicrotask
requestIdleCallback cancelIdleCallback getComputedStyle getSelection matchMedia devicePixelRatio innerWidth innerHeight
isSecureContext open close focus print scrollTo addEventListener removeEventListener dispatchEvent
Object Array String Number Boolean Symbol BigInt Math Date RegExp Error TypeError RangeError SyntaxError DOMException
JSON Promise Map Set WeakMap WeakSet WeakRef Proxy Reflect Intl Function eval
parseInt parseFloat isNaN isFinite encodeURIComponent decodeURIComponent encodeURI decodeURI escape unescape btoa atob
structuredClone ArrayBuffer SharedArrayBuffer DataView Uint8Array Uint8ClampedArray Uint16Array Uint32Array Int8Array
Int16Array Int32Array Float32Array Float64Array BigInt64Array BigUint64Array TextEncoder TextDecoder URL URLSearchParams
Blob File FileReader FormData Headers Request Response AbortController AbortSignal WebSocket EventSource Worker
BroadcastChannel MessageChannel XMLHttpRequest XMLSerializer DOMParser DOMPoint Image Audio AudioContext Option Notification
Event CustomEvent MouseEvent KeyboardEvent PointerEvent TouchEvent WheelEvent InputEvent ClipboardEvent DragEvent
Node NodeList Element HTMLElement HTMLInputElement HTMLSelectElement HTMLTextAreaElement HTMLButtonElement
HTMLAnchorElement HTMLCanvasElement HTMLImageElement HTMLVideoElement SVGElement SVGSVGElement CSS CSSStyleSheet
MutationObserver ResizeObserver IntersectionObserver PerformanceObserver RTCPeerConnection RTCSessionDescription
RTCIceCandidate MediaRecorder MediaStream MediaSource ImageData ImageBitmap createImageBitmap OffscreenCanvas Path2D
ClipboardItem PublicKeyCredential CompressionStream DecompressionStream ReadableStream WritableStream VideoDecoder
EncodedVideoChunk VideoFrame SpeechSynthesisUtterance speechSynthesis BarcodeDetector FontFace visualViewport
WebGLRenderingContext WebGL2RenderingContext Keyboard NodeFilter Range Selection""".split())

SPACE = re.compile(r"(?:\s+|//[^\n]*|/\*.*?\*/)+", re.S)
IDENT = re.compile(r"[A-Za-z_$][\w$]*")
NUMBER = re.compile(r"0[xXbBoO][\da-fA-F_]+n?|(?:\d[\d_]*\.?[\d_]*|\.\d[\d_]*)(?:[eE][+-]?\d+)?n?")
STRING = re.compile(r'"(?:[^"\\\n]|\\.)*"|\'(?:[^\'\\\n]|\\.)*\'', re.S)
REGEX = re.compile(r"/(?:[^/\\\[\n]|\\.|\[(?:[^\]\\\n]|\\.)*\])+/[a-z]*")
PUNCT = re.compile(r">>>=|\.\.\.|===|!==|\*\*=|<<=|>>=|>>>|&&=|\|\|=|\?\?=|=>|==|!=|<=|>=|&&|\|\||\?\?|\?\.(?!\d)|\+\+|--"
                   r"|[+\-*/%&|^]=|<<|>>|\*\*|[{}()\[\];,<>+\-*/%&|^!~?:=.@#]")


def tokens(text: str, pos: int = 0, inside: bool = False) -> tuple[list[tuple[str, str, int]], int]:
    """(kind, text, place) of every token; kinds are name, value and mark. Inside a template it ends at its `}`."""
    out: list[tuple[str, str, int]] = []
    depth = 0
    while pos < len(text):
        m = SPACE.match(text, pos)
        if m:
            pos = m.end()
            continue
        c = text[pos]
        if c == "`":
            start = pos
            pos += 1
            out.append(("value", "`", start))
            while text[pos] != "`":
                if text[pos] == "\\":
                    pos += 2
                elif text.startswith("${", pos):
                    # The parts of a template stand in brackets of their own, so they read as expressions.
                    out.append(("mark", "(", pos))
                    part, pos = tokens(text, pos + 2, True)
                    out += part + [("mark", ")", pos)]
                    pos += 1
                else:
                    pos += 1
            pos += 1
            out.append(("value", "`", pos))
            continue
        if c == "/":
            last = out[-1] if out else ("mark", ";", 0)
            starts = last[0] == "mark" and last[1] not in (")", "]", "}") or last[0] == "name" and last[1] in KEYWORDS - {"this", "super", "true", "false", "null"}
            m = REGEX.match(text, pos) if starts else None
            if m:
                out.append(("value", m[0], pos))
                pos = m.end()
                continue
        for kind, pattern in (("value", STRING), ("name", IDENT), ("value", NUMBER), ("mark", PUNCT)):
            m = pattern.match(text, pos)
            if m:
                break
        else:
            raise ValueError(f"cannot read line {text.count(chr(10), 0, pos) + 1}: {text[pos:pos + 40]!r}")
        if inside and kind == "mark" and m[0] in "{}":
            depth += 1 if m[0] == "{" else -1
            if depth < 0:
                return out, pos
        out.append((kind, m[0], pos))
        pos = m.end()
    return out, pos


def _pairs(tk: list[tuple[str, str, int]]) -> dict[int, int]:
    """Index of each opening bracket <-> index of its closing one."""
    pairs, stack = {}, []
    for i, (kind, v, _) in enumerate(tk):
        if kind == "mark" and v in "([{":
            stack.append(i)
        elif kind == "mark" and v in ")]}" and stack:
            j = stack.pop()
            pairs[i], pairs[j] = j, i
    return pairs


def odd_brackets(tk: list[tuple[str, str, int]]) -> list[int]:
    """Places of the brackets without their other half. The browser runs nothing of such a file."""
    stack, odd = [], []
    for kind, v, pos in tk:
        if kind == "mark" and v in "([{":
            stack.append((v, pos))
        elif kind == "mark" and v in ")]}":
            if stack and stack[-1][0] + v in ("()", "[]", "{}"):
                stack.pop()
            else:
                odd.append(pos)
    return odd + [pos for _, pos in stack]


def undefined(text: str, known: set[str] = frozenset()) -> list[tuple[str, int]]:
    """Names that are not declared where they are used, each with the first such line."""
    tk, _ = tokens(text)
    if odd := odd_brackets(tk):
        return [(f"(a bracket without its other half: {text[pos]})", text.count("\n", 0, pos) + 1) for pos in odd[:1]]
    n = len(tk)
    pair = _pairs(tk)
    scopes: dict[str, list[tuple[int, int]]] = {}
    block: list[int] = []  # for each token: the bracket { it stands in, or -1
    stack: list[int] = []
    for i, (kind, v, _) in enumerate(tk):
        if kind == "mark" and v == "}" and stack:
            stack.pop()
        block.append(stack[-1] if stack else -1)
        if kind == "mark" and v == "{":
            stack.append(i)

    def is_mark(i: int, *marks: str) -> bool:
        return 0 <= i < n and tk[i][0] == "mark" and tk[i][1] in marks

    def around(i: int) -> tuple[int, int]:
        """The block that a token stands in."""
        return (block[i], pair.get(block[i], n)) if block[i] >= 0 else (0, n)

    def end_of(i: int, *stops: str) -> int:
        """Where the expression or statement that begins at i ends."""
        while i < n and not is_mark(i, ")", "]", "}", *stops):
            i = pair[i] + 1 if is_mark(i, "(", "[", "{") and i in pair else i + 1
        return i

    def declare(lo: int, hi: int, scope: tuple[int, int]) -> None:
        for i in range(lo, hi):
            if tk[i][0] == "name" and tk[i][1] not in KEYWORDS and not is_mark(i + 1, ":") and not is_mark(i - 1, ".", "?."):
                scopes.setdefault(tk[i][1], []).append(scope)

    def with_body(lo: int, after: int) -> tuple[int, int]:
        """From the parameters to the end of what follows them."""
        return (lo, pair.get(after, n)) if is_mark(after, "{") else (lo, end_of(after, ",", ";"))

    def is_method(i: int) -> bool:
        """name(…) { … } in an object or a class."""
        return is_mark(i + 1, "(") and is_mark(pair.get(i + 1, -9) + 1, "{") and tk[i][1] not in ("if", "for", "while", "switch", "catch", "with")

    loop = -1  # the bracket of the for (…) that is being read
    for i, (kind, v, _) in enumerate(tk):
        if kind == "mark" and v == "=>":
            lo = pair.get(i - 1, i) if is_mark(i - 1, ")") else i - 1
            declare(lo, i, with_body(lo, i + 1))
        if kind != "name" or is_mark(i - 1, ".", "?."):
            continue
        if v == "for":
            loop = i + 1 if is_mark(i + 1, "(") else i + 2
        elif v in ("function", "class", "catch"):
            j = i + 1
            if is_mark(j, "*"):
                j += 1
            if j < n and tk[j][0] == "name" and v != "catch":
                declare(j, j + 1, around(i))
                j += 1
            if v != "class" and is_mark(j, "("):
                declare(j, pair.get(j, j), with_body(j, pair.get(j, j) + 1))
        elif is_method(i):
            declare(i + 1, pair[i + 1], with_body(i + 1, pair[i + 1] + 1))
        elif v in ("const", "let", "var"):
            scope = around(i)
            if loop < i < pair.get(loop, -1):
                scope = with_body(loop, pair[loop] + 1)
            j = i + 1
            while j < n:
                stop = pair.get(j, j) + 1 if is_mark(j, "{", "[") else j + 1
                declare(j, stop, scope)
                j = stop
                while j < n and not is_mark(j, ",", ";", ")", "}", "]") and tk[j][1] not in ("of", "in"):
                    j = pair[j] + 1 if is_mark(j, "(", "[", "{") and j in pair else j + 1
                if not is_mark(j, ","):
                    break
                j += 1

    out: dict[str, int] = {}
    skip = known | KEYWORDS | BROWSER
    for i, (kind, v, pos) in enumerate(tk):
        if kind != "name" or v in skip or v in out or is_mark(i - 1, ".", "?.", "#"):
            continue
        if any(lo <= i <= hi for lo, hi in scopes.get(v, ())):
            continue
        if is_mark(i + 1, ":") and is_mark(i - 1, "{", ",", ";", "}"):
            continue  # the name of a property, or a label
        if is_mark(i - 1, "{", ",", "}", ";", "*") and is_method(i):
            continue
        if i and tk[i - 1][1] in ("async", "get", "set", "static", "typeof", "break", "continue"):
            continue
        out[v] = text.count("\n", 0, pos) + 1
    return sorted(out.items(), key=lambda x: x[1])


def scripts(html: str) -> str:
    """The scripts inside a page, with everything else left out but the line breaks."""
    out, last = "", 0
    for m in re.finditer(r"<script>(.*?)</script>", html, re.S):
        out += "\n" * html.count("\n", last, m.start(1)) + m[1] + ";"
        last = m.end(1)
    return out


if __name__ == "__main__":
    import page_inventory
    files = page_inventory.page_files()
    known = {n.split(" ", 1)[1] for n in page_inventory.inventory(files) if n.startswith("window ")}
    for f in sys.argv[1:] or [f for f in files if not f.endswith(".css")]:
        code = scripts(files[f]) if f.endswith(".html") else files[f]
        for name, line in undefined(code, known):
            print(f"{f}:{line} {name}")
