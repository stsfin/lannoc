"""Z9 Control Center — results from the user's own Speedtest Tracker, and starting a test there.

API v1 (github.com/alexjustesen/speedtest-tracker): GET /api/v1/results comes in no promised order unless asked, `download`
is bytes per second next to `download_bits`, and `created_at` has no time zone. `data` holds what Ookla's tool said,
with a UTC time, the server's name, jitter and the latency under load. POST /api/v1/speedtests/run queues a test. The
older app only had /api/speedtest/latest, in Mbit/s.
"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from typing import Any

from lannoc_common import KeyedError, build_base_url, http_get_text, local_now_iso, open_url, redact_secret, secret_for, to_float

SOURCE = "speedtest-tracker"
_NEWEST = "/api/v1/results?sort=-created_at&page%5Bsize%5D=30"
_ENDPOINTS = (_NEWEST, "/api/v1/results", "/api/v1/results/latest", "/api/speedtest/latest")
_WAIT_SEC = 150.0  # a test there takes about half a minute, plus the queue
_POLL_SEC = 3.0


def _config(saved: dict[str, Any] | None) -> dict[str, Any]:
    cfg = (saved or {}).get("speedtestTracker")
    return cfg if isinstance(cfg, dict) else {}


def is_chosen(saved: dict[str, Any] | None) -> bool:
    """The user wants the speed tests of Z9 to be made by the Speedtest Tracker."""
    cfg = _config(saved)
    return bool(cfg.get("useForIspTest") and str(cfg.get("host") or "").strip())


def wants_sync_on_scan(saved: dict[str, Any] | None) -> bool:
    cfg = _config(saved)
    return bool((cfg.get("enabled") or cfg.get("useForIspTest")) and cfg.get("autoSyncOnScan", True) and str(cfg.get("host") or "").strip())


def _base(cfg: dict[str, Any]) -> str:
    https = bool(cfg.get("https"))
    base, _host = build_base_url(str(cfg.get("host") or ""), "https" if https else "http")
    if not base:
        raise KeyedError("ui.rosHostRequired", "Host / IP is required.")
    if base.count(":") == 1 or base.endswith("]"):  # no port in the address itself
        try:
            port = int(cfg.get("port") or 0)
        except (TypeError, ValueError):
            port = 0
        if 1 <= port <= 65535:
            base += f":{port}"
    return base


def connection(saved: dict[str, Any] | None, typed: dict[str, Any] | None = None) -> tuple[str, str]:
    """(address, token): the saved ones, or what stands in the form. The saved token only goes to the saved address."""
    kept, new = _config(saved), {k: v for k, v in (typed or {}).items() if v not in (None, "")}
    base = _base({**kept, **new})
    token = secret_for(new.get("token"), kept.get("token"), base, _base(kept) if kept.get("host") else base)
    return base, token


def _mbps(row: dict[str, Any], key: str) -> float | None:
    bits = to_float(row.get(f"{key}_bits"))
    if bits is not None:
        return round(bits / 1_000_000.0, 2)
    value = to_float(row.get(key))
    if value is None:
        return None
    return round(value * 8.0 / 1_000_000.0, 2) if value > 10000 else round(value, 2)  # the old app answers in Mbit/s


def _part(data: Any, *path: str) -> Any:
    for key in path:
        data = data.get(key) if isinstance(data, dict) else None
    return data


def as_sample(row: dict[str, Any]) -> dict[str, Any] | None:
    """A finished result as a sample of the speed test history; None for one that failed or still runs."""
    down = _mbps(row, "download")
    if str(row.get("status") or "completed") != "completed" or row.get("failed") is True or not down:
        return None
    raw = row.get("data")
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except ValueError:
            raw = None
    made = str(row.get("created_at") or row.get("updated_at") or "")
    ping = to_float(row.get("ping"))
    server = _part(raw, "server", "name") or _part(row, "server", "name") or _part(row, "server", "location") or row.get("server_name") or ""
    sample = {"ts": str(_part(raw, "timestamp") or made or local_now_iso()), "savedTs": made, "mbps": down, "uploadMbps": _mbps(row, "upload"),
              "latencyMs": None if ping is None else round(ping, 1), "jitter_ms": to_float(_part(raw, "ping", "jitter")),
              "loaded_ms": to_float(_part(raw, "download", "latency", "iqm")), "server": str(server), "source": SOURCE}
    return sample


def _headers(token: str) -> dict[str, str]:
    return {"Accept": "application/json", **({"Authorization": f"Bearer {token}"} if token else {})}


def _get(base: str, token: str, path: str) -> Any:
    answer = json.loads(http_get_text(f"{base}{path}", headers=_headers(token), timeout_sec=6.0, insecure_ssl=True, secret_to_redact=token))
    return answer["data"] if isinstance(answer, dict) and "data" in answer else answer


def fetch_results(base: str, token: str) -> dict[str, Any]:
    """{"ok", "count", "latest", "history"}: the newest finished tests, oldest first."""
    first_error: Exception | None = None
    for path in _ENDPOINTS:
        try:
            data = _get(base, token, path)
        except (RuntimeError, ValueError) as exc:
            first_error = first_error or exc
            if isinstance(exc, KeyedError):  # it did not answer at all, or sends us elsewhere
                break
            continue
        rows = [data] if isinstance(data, dict) else data if isinstance(data, list) else []
        samples = [s for s in (as_sample(r) for r in rows if isinstance(r, dict)) if s]
        if samples:
            samples.sort(key=lambda s: s["savedTs"] or s["ts"])
            return {"ok": True, "count": len(samples), "latest": samples[-1], "history": samples}
        if isinstance(data, list):  # it answered: there is nothing finished yet
            raise KeyedError("stErrNone", "The Speedtest Tracker answered, but it has no finished tests yet.")
    if isinstance(first_error, KeyedError):
        raise first_error
    if first_error:
        raise RuntimeError(str(first_error))
    raise KeyedError("stErrNone", "The Speedtest Tracker answered, but it has no finished tests yet.")


def run_test(base: str, token: str, wait_sec: float = _WAIT_SEC, poll_sec: float = _POLL_SEC) -> dict[str, Any]:
    """Starts a test on the Speedtest Tracker and waits for its result."""
    req = urllib.request.Request(f"{base}/api/v1/speedtests/run", data=b"", headers=_headers(token), method="POST")
    try:
        with open_url(req, 10.0, insecure=True) as resp:
            started = json.loads(resp.read().decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            raise KeyedError("stErrRight", "The Speedtest Tracker does not let this token start a test. Create a token there with the right to run speed tests.") from None
        if exc.code in (404, 405):
            raise KeyedError("stErrOld", "This version of Speedtest Tracker cannot start a test for Z9 Control Center. Update it, or start the test there.") from None
        raise RuntimeError(redact_secret(str(exc), token)) from None
    except (OSError, ValueError) as exc:
        if isinstance(exc, KeyedError):
            raise
        raise RuntimeError(redact_secret(str(exc), token)) from None
    number = _part(started, "data", "id")
    if not isinstance(number, int):
        raise RuntimeError("Speedtest Tracker did not say which test it started")
    until = time.monotonic() + wait_sec
    while time.monotonic() < until:
        time.sleep(poll_sec)
        try:
            row = _get(base, token, f"/api/v1/results/{number}")
        except (RuntimeError, ValueError):
            continue  # one missed answer does not end the test
        status = str(row.get("status") or "") if isinstance(row, dict) else ""
        if status == "completed":
            sample = as_sample(row)
            if sample:
                return sample
        if status in ("completed", "failed", "skipped"):
            raise KeyedError("stErrFailed", "The test on the Speedtest Tracker did not succeed. Its own page says why.")
    raise KeyedError("stErrSlow", "The Speedtest Tracker has not finished the test yet. The result comes with the next sync.")
