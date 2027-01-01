"""The entry of the Microsoft Store app among the startup apps of Windows (desktop:StartupTask in packaging/windows/msix/AppxManifest.xml).

Only a program with a package may ask for it, through the Windows Runtime. Python has no access to that by itself, so its
functions are called by their place in the interface, as Windows.ApplicationModel.winmd lists them.
"""
from __future__ import annotations

import ctypes
import threading
import time
import uuid
from typing import Any

TASK = "Z9AtSignIn"  # the TaskId in the manifest
STATES = {0: "off", 1: "blocked", 2: "on", 3: "blocked", 4: "on"}  # 1: turned off in Task Manager, 3 and 4: decided by the organization
_STARTED_BY_TASK = 1020  # ActivationKind.StartupTask
_STARTUP_TASKS = "ee5b60bd-a148-41a7-b26e-e8b88a1e62f8"
_APP_INSTANCES = "9d11e77f-9ea6-47af-a6ec-46784c5ba254"
_ASYNC_INFO = "00000036-0000-0000-c000-000000000046"
_LOCK = threading.Lock()


def _ok(result: int) -> None:
    if result < 0:
        raise OSError(f"Windows answered 0x{result & 0xFFFFFFFF:08X}")


def _call(thing: ctypes.c_void_p, place: int, *args: Any) -> None:
    table = ctypes.cast(thing, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    kinds = [type(a) if isinstance(a, ctypes.c_void_p) else ctypes.c_void_p for a in args]
    _ok(ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *kinds)(table[place])(thing, *args))


def _release(thing: ctypes.c_void_p) -> None:
    if thing:
        table = ctypes.cast(thing, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
        ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(table[2])(thing)


def _guid(text: str) -> Any:
    return ctypes.create_string_buffer(uuid.UUID(text).bytes_le, 16)


class _Text:
    """An HSTRING for as long as the block runs."""

    def __init__(self, text: str) -> None:
        self.text, self.handle = text, ctypes.c_void_p()

    def __enter__(self) -> ctypes.c_void_p:
        _ok(ctypes.WinDLL("combase").WindowsCreateString(ctypes.c_wchar_p(self.text), len(self.text), ctypes.byref(self.handle)))
        return self.handle

    def __exit__(self, *_exc: Any) -> None:
        ctypes.WinDLL("combase").WindowsDeleteString(self.handle)


def _factory(name: str, interface: str) -> ctypes.c_void_p:
    runtime = ctypes.WinDLL("combase")
    runtime.RoInitialize(1)  # an answer below zero: this thread is already set up in another way, which does no harm
    found = ctypes.c_void_p()
    with _Text(name) as text:
        _ok(runtime.RoGetActivationFactory(text, _guid(interface), ctypes.byref(found)))
    return found


def _wait(operation: ctypes.c_void_p, seconds: float = 10.0) -> None:
    info, status = ctypes.c_void_p(), ctypes.c_int(0)
    _call(operation, 0, _guid(_ASYNC_INFO), ctypes.byref(info))
    try:
        until = time.monotonic() + seconds
        while True:
            _call(info, 7, ctypes.byref(status))
            if status.value:
                break
            if time.monotonic() > until:
                raise OSError("Windows did not answer in time")
            time.sleep(0.02)
        if status.value != 1:
            code = ctypes.c_long(0)
            _call(info, 8, ctypes.byref(code))
            _ok(code.value)
            raise OSError("Windows stopped the request")
    finally:
        _release(info)


def _startup_task(want: bool | None) -> int:
    """The state of the entry, after turning it on or off. None only looks."""
    tasks = _factory("Windows.ApplicationModel.StartupTask", _STARTUP_TASKS)
    asked, task, state = ctypes.c_void_p(), ctypes.c_void_p(), ctypes.c_int(0)
    try:
        with _Text(TASK) as name:
            _call(tasks, 7, name, ctypes.byref(asked))
        _wait(asked)
        _call(asked, 8, ctypes.byref(task))
        if want:
            answer = ctypes.c_void_p()
            _call(task, 6, ctypes.byref(answer))
            try:
                _wait(answer)
            finally:
                _release(answer)
        elif want is not None:
            _call(task, 7)
        _call(task, 8, ctypes.byref(state))
        return state.value
    finally:
        for thing in (task, asked, tasks):
            _release(thing)


def startup(want: bool | None = None) -> str:
    """on, off or blocked; empty when Windows does not say."""
    if not hasattr(ctypes, "WinDLL"):
        return ""
    with _LOCK:
        try:
            return STATES.get(_startup_task(want), "")
        except OSError as exc:
            print(f"[startup] Windows did not answer about the startup entry: {exc}", flush=True)
            return ""


def started_at_sign_in() -> bool:
    """Whether Windows started this program by that entry, and not somebody who wants to see it."""
    if not hasattr(ctypes, "WinDLL"):
        return False
    apps = how = ctypes.c_void_p()
    try:
        apps, how, kind = _factory("Windows.ApplicationModel.AppInstance", _APP_INSTANCES), ctypes.c_void_p(), ctypes.c_int(0)
        _call(apps, 7, ctypes.byref(how))
        if not how:
            return False
        _call(how, 6, ctypes.byref(kind))
        return kind.value == _STARTED_BY_TASK
    except OSError:
        return False
    finally:
        _release(how)
        _release(apps)
