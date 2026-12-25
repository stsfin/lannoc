"""How a script on an endpoint sends its result back: the addresses it posts to and the lines that do it."""
from __future__ import annotations

from typing import Any


LOGS_CALLBACK_PATH = "/api/v56/rmm-agent/logs/callback"
CONTAINERS_CALLBACK_PATH = "/api/v56/rmm-agent/containers/callback"
REGISTRY_CALLBACK_PATH = "/api/v56/rmm-agent/registry/callback"


# These scripts post their results back through the RMM Scripting SDK that dispatch_signed_command injects
# (build_script_preamble): it finds the agent config wherever the agent keeps it, reads its `server` key,
# honours the certificate pin and, on macOS, posts with curl because a stock Mac has no working python3.
def _ps_post(payload_expr: str, path: str) -> str:
    """PowerShell lines that post `payload_expr` (a hashtable literal) to `path`, failing loudly."""
    return (
        "$ErrorActionPreference='Stop'\n"
        "if (-not $script:_lmCfg) { throw 'Agent config not found' }\n"
        f"Invoke-RmmCallback {payload_expr} '{path}'\n"
    )


def _sh_post_pipe(path: str) -> str:
    """Shell tail that posts the JSON on stdin to `path` and fails the command if the post fails."""
    return f" | {{ LANNOC_CB_PATH='{path}'; export LANNOC_CB_PATH; _lannoc_cb -; }} || {{ echo 'callback to the server failed' >&2; exit 1; }}\n"


def _py_post(code: str, path: str) -> str:
    """Shell script that runs `code` with python3 and posts the JSON it writes to the file sys.argv[1]. The result goes
    through a file: a pipe would hide that the code failed."""
    return ("_LM_T=$(mktemp); trap 'rm -f \"$_LM_T\"' EXIT\n"
            "python3 - \"$_LM_T\" <<'PY' || exit 1\n" + code + "PY\ncat \"$_LM_T\"" + _sh_post_pipe(path))


def _os(os_name: Any) -> str:
    from lannoc_rmm_agent import os_kind
    return os_kind(os_name)
