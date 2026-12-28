"""Runs the test suite in groups at the same time, each with a data folder of its own (docs/TESTING-GUIDE.md).

    py -3 tests/run_all.py                          the full suite
    py -3 tests/run_all.py test_router test_tls     only these files

Ends with "ALL TESTS PASSED" and exit code 0, or shows every failure and ends with exit code 1.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

TESTS = Path(__file__).resolve().parent
GROUPS = 8
LIMIT_SEC = 1200


def groups_of(names: list[str]) -> list[list[str]]:
    if names:
        names = [Path(n).stem for n in names]
        missing = [n for n in names if not (TESTS / f"{n}.py").is_file()]
        if missing:
            raise SystemExit(f"No such test file: {', '.join(missing)}")
    else:  # the biggest files first, spread over the groups
        names = [p.stem for p in sorted(TESTS.glob("test_*.py"), key=lambda p: (-p.stat().st_size, p.name))]
    return [g for g in (names[i::GROUPS] for i in range(GROUPS)) if g]


def failures(text: str) -> str:
    """The blocks of failed tests in the output of unittest, or its end when it broke off."""
    blocks = re.findall(r"^=+\n((?:FAIL|ERROR): .*?)(?=^=+\n|^-+\nRan \d+ test)", text, re.M | re.S)
    return "\n".join(b.strip()[:3000] + "\n" for b in blocks) or text[-3000:]


def main(names: list[str]) -> int:
    base, began, runs = Path(tempfile.mkdtemp(prefix="z9_tests_")), time.monotonic(), []
    for i, group in enumerate(groups_of(names)):
        data = base / f"data{i}"
        data.mkdir()
        log = base / f"group{i}.txt"
        with log.open("wb") as out:
            runs.append((group, log, subprocess.Popen(
                [sys.executable, "-W", "ignore", "-m", "unittest", *group], cwd=TESTS, stdout=out, stderr=subprocess.STDOUT,
                env={**os.environ, "DATA_DIR": str(data), "PYTHONUTF8": "1"}, creationflags=getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0))))
    ran = skipped = bad = 0
    for group, log, proc in runs:
        late = False
        try:
            proc.wait(max(1, LIMIT_SEC - (time.monotonic() - began)))
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
            late = True
        text = log.read_text(encoding="utf-8", errors="replace").replace("\r", "")
        count, skips = re.search(r"^Ran (\d+) test", text, re.M), re.search(r"skipped=(\d+)", text)
        ran += int(count[1]) if count else 0
        skipped += int(skips[1]) if skips else 0
        if proc.returncode or not count:
            bad += 1
            print(f"##### Failed{' (took too long)' if late else ''}, whole output: {log}\n{failures(text)}", flush=True)
            if os.environ.get("GITHUB_ACTIONS"):  # shown on the page of the run, also to those who may not read its log
                for block in re.split(r"\n(?=(?:FAIL|ERROR): )", failures(text))[:5]:
                    print("::error::" + block[:1500].replace("%", "%25").replace("\n", "%0A"), flush=True)
    print(f"{ran} tests, {skipped} skipped, {time.monotonic() - began:.0f} s")
    if bad:
        print(f"NOT PASSED: {bad} of {len(runs)} groups have failures")
        return 1
    print("ALL TESTS PASSED")
    shutil.rmtree(base, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
