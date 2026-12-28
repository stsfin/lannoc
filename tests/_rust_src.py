"""Shared helper for Python tests that inspect Rust agent sources across agent-rust/src/**/*.rs."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def rust_sources(root: Path = ROOT) -> dict[str, str]:
    src_dir = root / "agent-rust" / "src"
    return {
        p.relative_to(src_dir).as_posix(): p.read_text(encoding="utf-8")
        for p in sorted(src_dir.rglob("*.rs"))
    }


def all_rust_source(root: Path = ROOT) -> str:
    return "\n\n".join(rust_sources(root).values())


def find_rust_file_containing(needle: str, root: Path = ROOT) -> str:
    for rel, txt in rust_sources(root).items():
        if needle in txt:
            return txt
    raise AssertionError(f"{needle!r} not found in any file under agent-rust/src/")
