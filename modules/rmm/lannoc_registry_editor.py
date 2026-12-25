"""The registry of a Windows endpoint: the scripts that read and change it, and the last key that was read."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from lannoc_msp_store import _LOCK, _load, _now_iso, _save


_VALID_HIVES = ("HKLM", "HKCU", "HKU", "HKCR", "HKCC")
_REG_TEXT_RE = re.compile(r"[^\x00-\x1f]*")  # names are quoted in the scripts: only control characters are refused
_REG_SUBKEYS_MAX = 500
_REG_VALUES_MAX = 300
# .NET's registry classes instead of the PowerShell provider: that one treats * and ? in a value name as wildcards.
_REG_PS = r"""$ErrorActionPreference='Stop'
$root = [Microsoft.Win32.Registry]::%(root)s; $sub = %(sub)s; $name = %(name)s
"""
_REG_LIST_PS = r"""$k = if ($sub) { $root.OpenSubKey($sub) } else { $root }
if (-not $k) { throw "Registry key not found: $($root.Name)\$sub" }
$names = @($k.GetSubKeyNames() | Sort-Object)
$vn = @($k.GetValueNames() | Sort-Object)
$vals = @($vn | Select-Object -First %(vmax)d | ForEach-Object {
  $kind = $k.GetValueKind($_); $v = $k.GetValue($_, $null, 'DoNotExpandEnvironmentNames')
  $t = if ($v -is [byte[]]) { ($v | Select-Object -First 200 | ForEach-Object { $_.ToString('X2') }) -join ' ' }
    elseif ($v -is [string[]]) { $v -join "`n" }
    elseif ($v -is [int]) { [string][BitConverter]::ToUInt32([BitConverter]::GetBytes($v), 0) }
    elseif ($v -is [long]) { [string][BitConverter]::ToUInt64([BitConverter]::GetBytes($v), 0) } else { [string]$v }
  @{ name=$_; kind=[string]$kind; value=$t.Substring(0, [Math]::Min(400, $t.Length)); cut=($t.Length -gt 400 -or ($v -is [byte[]] -and $v.Length -gt 200)) }
})
%(post)sWrite-Output ('OK:' + $names.Count + ':' + $vn.Count)
"""


def _reg_number(value: str, bits: int) -> int | None:
    """A DWORD or QWORD as typed (decimal or 0x…) as the signed number .NET takes, None when it is not one."""
    try:
        num = int(str(value).strip(), 0)
    except ValueError:
        return None
    if not 0 <= num < 2 ** bits:
        return None
    return num - 2 ** bits if num >= 2 ** (bits - 1) else num


def build_registry_op_script(action: str, hive: str, subkey: str, name: str = "", value: str = "", reg_type: str = "String") -> tuple[str, str] | tuple[None, dict[str, Any]]:
    """(shell, script), or (None, why not as error_key and error). Changing a value also sends the key's new contents.
    HKCU is the hive of the account the agent runs as (SYSTEM), not the signed-in user's."""
    from lannoc_common import ps_literal
    from lannoc_agent_callbacks import REGISTRY_CALLBACK_PATH, _ps_post
    act = str(action or "list").strip().lower()
    if act not in ("list", "set", "delete_value"):
        return None, {"error": f"Unsupported registry action '{act}'"}
    hv = str(hive or "HKLM").strip().upper()
    if hv not in _VALID_HIVES:
        return None, {"error": f"Invalid registry hive '{hv}'"}
    sk = str(subkey or "").strip().strip("\\")
    if not _REG_TEXT_RE.fullmatch(sk) or len(sk) > 400:
        return None, {"error_key": "v90ErrRegPath", "error": "This is not a valid registry key."}
    nm = str(name or "").strip()
    if act != "list" and (not nm or not _REG_TEXT_RE.fullmatch(nm) or len(nm) > 255):
        return None, {"error_key": "v90ErrRegName", "error": "Enter the name of the value."}
    root = {"HKLM": "LocalMachine", "HKCU": "CurrentUser", "HKU": "Users", "HKCR": "ClassesRoot", "HKCC": "CurrentConfig"}[hv]
    head = _REG_PS % {"root": root, "sub": ps_literal(sk), "name": ps_literal(nm)}
    listing = _REG_LIST_PS % {"vmax": _REG_VALUES_MAX, "post": _ps_post(
        f"@{{ hive='{hv}'; subkey=$sub; subkeys=@($names | Select-Object -First {_REG_SUBKEYS_MAX}); subkeys_total=$names.Count; values=$vals; values_total=$vn.Count }}",
        REGISTRY_CALLBACK_PATH)}
    if act == "list":
        return "powershell", head + listing
    if not sk:
        return None, {"error_key": "v90ErrRegPath", "error": "This is not a valid registry key."}
    if act == "set":
        rt = reg_type or "String"
        if rt not in ("String", "ExpandString", "DWord", "QWord"):
            return None, {"error_key": "v90ErrRegType", "error": "Values of this type cannot be written here."}
        if rt in ("DWord", "QWord"):
            num = _reg_number(value, 32 if rt == "DWord" else 64)
            if num is None:
                return None, {"error_key": "v90ErrRegNumber", "error": "This type needs a whole number that fits in it, for example 1 or 0x1F."}
            val = f"[{'int' if rt == 'DWord' else 'long'}]({num})"
        else:
            val = ps_literal(str(value if value is not None else ""))
        # CreateSubKey opens the key when it is there and leaves its values alone.
        change = f"$k = $root.CreateSubKey($sub); $k.SetValue($name, {val}, '{rt}'); $k.Close()\nWrite-Output 'OK:set'\n"
    else:
        change = "$k = $root.OpenSubKey($sub, $true); if (-not $k) { throw \"Registry key not found: $sub\" }; $k.DeleteValue($name, $true); $k.Close()\nWrite-Output 'OK:deleted'\n"
    return "powershell", head + change + "try {\n" + listing + "} catch {}\n"


def store_registry_snapshot(data_dir: Path, agent_id: str, body: dict[str, Any]) -> dict[str, Any]:
    snap = {
        "hive": str(body.get("hive") or "HKLM")[:8],
        "subkey": str(body.get("subkey") or "")[:400],
        "subkeys": [str(x)[:255] for x in (body.get("subkeys") or [])[:_REG_SUBKEYS_MAX]],
        "values": [
            {"name": str(v.get("name") or "")[:255], "kind": str(v.get("kind") or "String")[:24],
             "value": str("" if v.get("value") is None else v["value"])[:500], "cut": bool(v.get("cut"))}
            for v in (body.get("values") or [])[:_REG_VALUES_MAX]
            if isinstance(v, dict)
        ],
        "updated_at": _now_iso(),
    }
    for what in ("subkeys", "values"):  # how many there are, when the endpoint sent only the first ones
        total = body.get(what + "_total")
        snap[what + "_total"] = total if isinstance(total, int) and total >= len(snap[what]) else len(snap[what])
    with _LOCK:
        st = _load(data_dir)
        st.setdefault("registry_snapshots", {})[agent_id] = snap
        _save(data_dir, st)
    return {"ok": True, "snapshot": snap}


def get_registry_snapshot(data_dir: Path, agent_id: str) -> dict[str, Any]:
    with _LOCK:
        st = _load(data_dir)
        snap = st.get("registry_snapshots", {}).get(agent_id) or {"hive": "HKLM", "subkey": "", "subkeys": [], "values": [], "updated_at": ""}
    return {"ok": True, "snapshot": snap}
