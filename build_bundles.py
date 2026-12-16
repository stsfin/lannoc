"""Build consolidated JS domain bundles from individual lannoc-v*.js IIFE modules (Phase 20.2).

Reduces 29 separate feature <script> HTTP requests in network-map.html down to 3 domain bundles:
  - lannoc-bundle-core.js       (v24..v40)
  - lannoc-bundle-ops.js        (v41..v54)
  - lannoc-bundle-enterprise.js (v55..v60)
"""
from __future__ import annotations

import pathlib

ROOT = pathlib.Path(__file__).resolve().parent

BUNDLES: dict[str, list[str]] = {
    "lannoc-bundle-core.js": [
        "lannoc-v24.js", "lannoc-v25.js", "lannoc-v26.js", "lannoc-v28.js",
        "lannoc-v29.js", "lannoc-v33.js", "lannoc-v35.js", "lannoc-v38.js",
        "lannoc-v39.js", "lannoc-v40.js",
    ],
    "lannoc-bundle-ops.js": [
        "lannoc-v41.js", "lannoc-v42.js", "lannoc-v43.js", "lannoc-v44.js",
        "lannoc-v45.js", "lannoc-v46.js", "lannoc-v47.js", "lannoc-v48.js",
        "lannoc-v49.js", "lannoc-v50.js", "lannoc-v51.js", "lannoc-v52.js",
        "lannoc-v53.js", "lannoc-v54.js",
    ],
    "lannoc-bundle-enterprise.js": [
        "lannoc-term.js", "lannoc-v55.js", "lannoc-v57.js", "lannoc-v59.js", "lannoc-v60.js", "lannoc-v61.js", "lannoc-v62.js", "lannoc-v63.js",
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
