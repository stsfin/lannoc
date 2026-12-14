"""Build consolidated JS domain bundles from individual lanmap-v*.js IIFE modules (Phase 20.2).

Reduces 29 separate feature <script> HTTP requests in network-map.html down to 3 domain bundles:
  - lanmap-bundle-core.js       (v24..v40)
  - lanmap-bundle-ops.js        (v41..v54)
  - lanmap-bundle-enterprise.js (v55..v60)
"""
from __future__ import annotations

import pathlib

ROOT = pathlib.Path(__file__).resolve().parent

BUNDLES: dict[str, list[str]] = {
    "lanmap-bundle-core.js": [
        "lanmap-v24.js", "lanmap-v25.js", "lanmap-v26.js", "lanmap-v28.js",
        "lanmap-v29.js", "lanmap-v33.js", "lanmap-v35.js", "lanmap-v38.js",
        "lanmap-v39.js", "lanmap-v40.js",
    ],
    "lanmap-bundle-ops.js": [
        "lanmap-v41.js", "lanmap-v42.js", "lanmap-v43.js", "lanmap-v44.js",
        "lanmap-v45.js", "lanmap-v46.js", "lanmap-v47.js", "lanmap-v48.js",
        "lanmap-v49.js", "lanmap-v50.js", "lanmap-v51.js", "lanmap-v52.js",
        "lanmap-v53.js", "lanmap-v54.js",
    ],
    "lanmap-bundle-enterprise.js": [
        "lanmap-term.js", "lanmap-v55.js", "lanmap-v57.js", "lanmap-v59.js", "lanmap-v60.js", "lanmap-v61.js", "lanmap-v62.js", "lanmap-v63.js",
    ],
}


def build_all() -> None:
    for out_name, sources in BUNDLES.items():
        parts = [f"/* Auto-generated LAN NOC domain bundle: {out_name} (sources: {', '.join(sources)}) */\n"]
        for src in sources:
            p = ROOT / src
            if not p.is_file():
                raise FileNotFoundError(f"Missing bundle source: {src}")
            parts.append(f"\n/* === {src} === */\n")
            parts.append(p.read_text(encoding="utf-8").rstrip() + ";\n")
        out_path = ROOT / out_name
        out_path.write_text("".join(parts), encoding="utf-8")
        print(f"Built {out_name:28s} ({out_path.stat().st_size // 1024:4d} KB from {len(sources)} modules)")


if __name__ == "__main__":
    build_all()
