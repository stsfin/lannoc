"""A QR code as SVG."""
from __future__ import annotations




def qr_svg(text: str, px: int = 84) -> str:
    """A real, scannable QR code (byte mode, ECC L) as SVG with the standard 4-module quiet zone."""
    from lannoc_guest_wifi import encode_qr_matrix
    m = encode_qr_matrix(str(text or ""))
    n = len(m) + 8
    cells = "".join(f'<rect x="{c + 4}" y="{r + 4}" width="1" height="1"/>' for r, row in enumerate(m) for c, dark in enumerate(row) if dark)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{px}" height="{px}" viewBox="0 0 {n} {n}" shape-rendering="crispEdges">'
            f'<rect width="{n}" height="{n}" fill="#fff"/><g fill="#000">{cells}</g></svg>')
