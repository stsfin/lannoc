"""The QR code encoder: a text as a matrix (bytes, error correction L, up to version 6), or as SVG."""
from __future__ import annotations

from typing import List, Tuple


# (version, size, data_codewords, ec_codewords_per_block, num_blocks, align_centers)
_QR_VERSIONS: List[Tuple[int, int, int, int, int, List[int]]] = [
    (1, 21, 19, 7, 1, []),
    (2, 25, 34, 10, 1, [6, 18]),
    (3, 29, 55, 15, 1, [6, 22]),
    (4, 33, 80, 20, 1, [6, 26]),
    (5, 37, 108, 26, 1, [6, 30]),
    (6, 41, 136, 18, 2, [6, 34]),
]

# Precomputed GF(256) exp/log tables with primitive polynomial 0x11d
_GF_EXP = [0] * 512
_GF_LOG = [0] * 256
_x = 1
for _i in range(255):
    _GF_EXP[_i] = _x
    _GF_LOG[_x] = _i
    _x <<= 1
    if _x & 0x100:
        _x ^= 0x11D
for _i in range(255, 512):
    _GF_EXP[_i] = _GF_EXP[_i - 255]


def _gf_mul(a: int, b: int) -> int:
    if a == 0 or b == 0:
        return 0
    return _GF_EXP[_GF_LOG[a] + _GF_LOG[b]]


def _rs_generator(degree: int) -> List[int]:
    poly = [1]
    for i in range(degree):
        nxt = [0] * (len(poly) + 1)
        factor = _GF_EXP[i]
        for j, coef in enumerate(poly):
            nxt[j] ^= coef
            nxt[j + 1] ^= _gf_mul(coef, factor)
        poly = nxt
    return poly


def _rs_remainder(data: List[int], ec_len: int) -> List[int]:
    gen = _rs_generator(ec_len)
    rem = list(data) + [0] * ec_len
    for i in range(len(data)):
        coef = rem[i]
        if coef != 0:
            for j in range(1, len(gen)):
                rem[i + j] ^= _gf_mul(gen[j], coef)
    return rem[len(data):]


def _format_bits_ecc_l(mask: int) -> int:
    # ECC-L indicator = 01 (binary), mask = 0..7 -> 5-bit data
    data = (0b01 << 3) | (mask & 0x7)
    rem = data << 10
    poly = 0b10100110111
    for i in range(14, 9, -1):
        if rem & (1 << i):
            rem ^= poly << (i - 10)
    return ((data << 10) | rem) ^ 0b101010000010010


def encode_qr_matrix(text: str) -> List[List[bool]]:
    """Return a 2D boolean matrix (True = dark module) for `text` using QR Byte mode ECC-L."""
    raw = text.encode("utf-8")
    # Pick smallest version (1..6) that fits 4-bit mode + 8-bit length + bytes + 4-bit terminator
    chosen = None
    for spec in _QR_VERSIONS:
        ver, size, data_cw, ec_cw, nblocks, aligns = spec
        # Byte mode overhead: 4 bits mode + 8 bits length = 12 bits -> max bytes = data_cw - 2
        if len(raw) <= data_cw - 2:
            chosen = spec
            break
    if chosen is None:
        # Truncate gracefully if an extraordinarily long SSID/password exceeds 134 bytes
        chosen = _QR_VERSIONS[-1]
        raw = raw[: chosen[2] - 2]

    ver, size, data_cw, ec_cw, nblocks, aligns = chosen

    # Build bit stream: Mode 0100 (Byte), 8-bit length, data bytes, terminator, pad bytes
    bits: List[int] = []

    def _push(val: int, width: int) -> None:
        for b in range(width - 1, -1, -1):
            bits.append((val >> b) & 1)

    _push(0b0100, 4)
    _push(len(raw), 8)
    for byte in raw:
        _push(byte, 8)
    # Terminator up to 4 zeros
    cap_bits = data_cw * 8
    term = min(4, cap_bits - len(bits))
    _push(0, term)
    # Pad to byte boundary
    while len(bits) % 8 != 0:
        bits.append(0)
    # Convert to codewords
    codewords = []
    for i in range(0, len(bits), 8):
        v = 0
        for b in range(8):
            v = (v << 1) | bits[i + b]
        codewords.append(v)
    pad_toggle = 0
    while len(codewords) < data_cw:
        codewords.append(0xEC if pad_toggle == 0 else 0x11)
        pad_toggle ^= 1

    # Split into RS blocks and interleave (for versions 1-6 all blocks are equal size)
    blk_size = data_cw // nblocks
    data_blocks = [codewords[i * blk_size : (i + 1) * blk_size] for i in range(nblocks)]
    ec_blocks = [_rs_remainder(b, ec_cw) for b in data_blocks]

    final_cw: List[int] = []
    for i in range(blk_size):
        for b in data_blocks:
            final_cw.append(b[i])
    for i in range(ec_cw):
        for e in ec_blocks:
            final_cw.append(e[i])

    final_bits: List[int] = []
    for cw in final_cw:
        for b in range(7, -1, -1):
            final_bits.append((cw >> b) & 1)

    # Create base matrix + function-module mask
    mat = [[False] * size for _ in range(size)]
    is_func = [[False] * size for _ in range(size)]

    def _set_func(r: int, c: int, dark: bool) -> None:
        if 0 <= r < size and 0 <= c < size:
            mat[r][c] = dark
            is_func[r][c] = True

    # Finder patterns + separators
    def _finder(tr: int, tc: int) -> None:
        for dr in range(-1, 8):
            for dc in range(-1, 8):
                r, c = tr + dr, tc + dc
                if 0 <= r < size and 0 <= c < size:
                    in_outer = 0 <= dr <= 6 and 0 <= dc <= 6
                    dark = in_outer and (
                        dr in (0, 6) or dc in (0, 6) or (2 <= dr <= 4 and 2 <= dc <= 4)
                    )
                    _set_func(r, c, dark)

    _finder(0, 0)
    _finder(0, size - 7)
    _finder(size - 7, 0)

    # Timing patterns
    for i in range(8, size - 8):
        _set_func(6, i, (i % 2) == 0)
        _set_func(i, 6, (i % 2) == 0)

    # Alignment patterns
    for ar in aligns:
        for ac in aligns:
            if (ar == 6 and ac == 6) or (ar == 6 and ac == size - 7) or (ar == size - 7 and ac == 6):
                continue
            for dr in range(-2, 3):
                for dc in range(-2, 3):
                    dark = max(abs(dr), abs(dc)) != 1
                    _set_func(ar + dr, ac + dc, dark)

    # Dark module + reserve format info areas
    _set_func(4 * ver + 9, 8, True)
    for i in range(9):
        if i != 6:
            is_func[8][i] = True
            is_func[i][8] = True
    for i in range(8):
        is_func[8][size - 1 - i] = True
    for i in range(7):
        is_func[size - 1 - i][8] = True

    # Place data bits in upward/downward 2-column zigzag
    bit_idx = 0
    col = size - 1
    upward = True
    while col > 0:
        if col == 6:
            col -= 1
        rows = range(size - 1, -1, -1) if upward else range(size)
        for r in rows:
            for dc in (0, -1):
                c = col + dc
                if not is_func[r][c]:
                    mat[r][c] = bool(final_bits[bit_idx]) if bit_idx < len(final_bits) else False
                    bit_idx += 1
        col -= 2
        upward = not upward

    # Evaluate all 8 mask patterns and pick lowest penalty
    def _mask_cond(m: int, r: int, c: int) -> bool:
        if m == 0:
            return (r + c) % 2 == 0
        if m == 1:
            return r % 2 == 0
        if m == 2:
            return c % 3 == 0
        if m == 3:
            return (r + c) % 3 == 0
        if m == 4:
            return ((r // 2) + (c // 3)) % 2 == 0
        if m == 5:
            return ((r * c) % 2) + ((r * c) % 3) == 0
        if m == 6:
            return (((r * c) % 2) + ((r * c) % 3)) % 2 == 0
        return (((r + c) % 2) + ((r * c) % 3)) % 2 == 0

    def _apply_format(grid: List[List[bool]], mask: int) -> None:
        fb = _format_bits_ecc_l(mask)
        # Around top-left finder
        coords1 = [
            (8, 0), (8, 1), (8, 2), (8, 3), (8, 4), (8, 5), (8, 7), (8, 8),
            (7, 8), (5, 8), (4, 8), (3, 8), (2, 8), (1, 8), (0, 8),
        ]
        # Bottom-left and top-right
        coords2 = [
            (size - 1, 8), (size - 2, 8), (size - 3, 8), (size - 4, 8),
            (size - 5, 8), (size - 6, 8), (size - 7, 8),
            (8, size - 8), (8, size - 7), (8, size - 6), (8, size - 5),
            (8, size - 4), (8, size - 3), (8, size - 2), (8, size - 1),
        ]
        for idx in range(15):
            bit = bool((fb >> (14 - idx)) & 1)
            r1, c1 = coords1[idx]
            r2, c2 = coords2[idx]
            grid[r1][c1] = bit
            grid[r2][c2] = bit

    def _penalty(grid: List[List[bool]]) -> int:
        pen = 0
        # Rule 1: runs of >= 5 same color in rows/cols
        for r in range(size):
            run = 1
            for c in range(1, size):
                if grid[r][c] == grid[r][c - 1]:
                    run += 1
                    if run == 5:
                        pen += 3
                    elif run > 5:
                        pen += 1
                else:
                    run = 1
        for c in range(size):
            run = 1
            for r in range(1, size):
                if grid[r][c] == grid[r - 1][c]:
                    run += 1
                    if run == 5:
                        pen += 3
                    elif run > 5:
                        pen += 1
                else:
                    run = 1
        # Rule 2: 2x2 blocks
        for r in range(size - 1):
            for c in range(size - 1):
                v = grid[r][c]
                if v == grid[r][c + 1] == grid[r + 1][c] == grid[r + 1][c + 1]:
                    pen += 3
        return pen

    best_grid = None
    best_pen = 10**9
    for m in range(8):
        cand = [row[:] for row in mat]
        for r in range(size):
            for c in range(size):
                if not is_func[r][c] and _mask_cond(m, r, c):
                    cand[r][c] = not cand[r][c]
        _apply_format(cand, m)
        p = _penalty(cand)
        if p < best_pen:
            best_pen = p
            best_grid = cand

    return best_grid or mat


# ══════════════════════════════════════════════════════════════════════════════
# 2. Pure-Python PNG Encoder & Crisp 5x7 Pixel Font for Branded PNG Posters
# ══════════════════════════════════════════════════════════════════════════════


def qr_svg(text: str, px: int = 84) -> str:
    """A real, scannable QR code (byte mode, ECC L) as SVG with the standard 4-module quiet zone."""
    m = encode_qr_matrix(str(text or ""))
    n = len(m) + 8
    cells = "".join(f'<rect x="{c + 4}" y="{r + 4}" width="1" height="1"/>' for r, row in enumerate(m) for c, dark in enumerate(row) if dark)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{px}" height="{px}" viewBox="0 0 {n} {n}" shape-rendering="crispEdges">'
            f'<rect width="{n}" height="{n}" fill="#fff"/><g fill="#000">{cells}</g></svg>')
