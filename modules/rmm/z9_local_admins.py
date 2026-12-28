"""Who is an administrator on an endpoint, new ones since the accepted list, and the scripts that change a local account."""
from __future__ import annotations

import re
import shlex
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from z9_agent_callbacks import _os
from z9_common import ps_literal
from z9_endpoint_snapshots import _LOCK, _load_fleet, _now_iso, _save_fleet


# What Windows does not allow in an account name is not allowed here either; every other name is quoted in the scripts.
_SAFE_USER_RE = re.compile(r'(?!-)[^\x00-\x1f"/\\\[\]:;|=,+*?<>@]{1,64}')


def _known_admins(agent: dict[str, Any]) -> list[str] | None:
    """The administrators the endpoint's last inventory scan found, or None when no scan has reported them."""
    found = agent.get("local_admins")
    return sorted({str(u) for u in found if u}) if isinstance(found, list) else None


_NO_ADMIN_SCAN = {"ok": False, "error_key": "localAdminErrNoAdminScan", "error": "The administrators of this endpoint are not known yet: run an inventory scan first."}


def check_admin_drift(data_dir: Path, agent: dict[str, Any]) -> dict[str, Any]:
    """Compares the administrators with the accepted ones. The first scan becomes the baseline. `new` says that this
    call found administrators that no earlier one reported."""
    aid = str(agent.get("agent_id") or "").strip()
    current = _known_admins(agent)
    if not aid or current is None:
        return dict(_NO_ADMIN_SCAN)
    with _LOCK:
        st = _load_fleet(data_dir)
        baselines = st.setdefault("admin_baselines", {})
        if aid not in baselines:
            baselines[aid] = {"admins": current, "accepted_at": _now_iso()}
            _save_fleet(data_dir, st)
            return {"ok": True, "drift": False, "new": False, "added": [], "removed": [], "baseline": current, "current": current}
        base = set(baselines[aid].get("admins") or [])
        added, removed = sorted(set(current) - base), sorted(base - set(current))
        alerts = st.setdefault("admin_drift_alerts", [])
        mine = [a for a in alerts if a.get("agent_id") == aid and not a.get("acknowledged")]
        new = bool(added) and not any(a.get("added_admins") == added for a in mine)
        for a in mine:
            if new or not added:
                a["acknowledged"] = True  # replaced by the new one, or no longer true
        if new:
            alerts.insert(0, {
                "id": f"adm_{len(alerts) + 1}_{int(datetime.now(timezone.utc).timestamp())}", "agent_id": aid,
                "hostname": str(agent.get("hostname") or aid), "added_admins": added, "removed_admins": removed,
                "detected_at": _now_iso(), "acknowledged": False,
            })
            st["admin_drift_alerts"] = alerts[:200]
        if new or mine:
            _save_fleet(data_dir, st)
    return {"ok": True, "drift": bool(added), "new": new, "added": added, "removed": removed, "baseline": sorted(base), "current": current}


def take_local_admins(data_dir: Path, ag: dict[str, Any], names: list[Any]) -> None:
    """The administrators an inventory scan found: a new one is an alert, until it is accepted or gone. Call it with the
    RMM state lock held and save the state after."""
    import secrets
    from z9_rmm_agent import _alert_i18n, _psa_alert_ticket, drop_alerts
    ag["local_admins"] = [str(n).strip()[:104] for n in names[:200] if str(n or "").strip()]
    ag["local_admins_at"] = _now_iso()
    res = check_admin_drift(data_dir, ag)
    if res.get("new") or not res.get("drift"):
        drop_alerts(data_dir, ag, "rmmAlertAdminTitle")
    if res.get("new"):
        who, host = ", ".join(res["added"][:5])[:200], str(ag.get("hostname") or ag.get("agent_id") or "")
        alert = {"id": "alrt_" + secrets.token_hex(5), "title": f"New administrator: {who}"[:140],
                 "message": f"These accounts are now administrators on {host}: {who}. Accept them as the baseline or take the rights away.",
                 **_alert_i18n("rmmAlertAdminTitle", {"who": who}, "localAdminAlertAdminMsg", {"who": who, "host": host}),
                 "severity": "err", "created_at": _now_iso()}
        ag.setdefault("alerts", []).insert(0, alert)
        del ag["alerts"][40:]
        _psa_alert_ticket(data_dir, ag, alert["title"], "err", alert)


def accept_admin_baseline(data_dir: Path, agent: dict[str, Any], seen: list[Any] | None = None) -> dict[str, Any]:
    """`seen`: the administrators the page showed. One that a scan has found since then is not accepted unseen."""
    aid = str(agent.get("agent_id") or "").strip()
    current = _known_admins(agent)
    if not aid or current is None:
        return dict(_NO_ADMIN_SCAN)
    with _LOCK:
        st = _load_fleet(data_dir)
        baselines = st.setdefault("admin_baselines", {})
        known = {*map(str, seen), *((baselines.get(aid) or {}).get("admins") or [])} if isinstance(seen, list) else set(current)
        accepted = [u for u in current if u in known]
        baselines[aid] = {"admins": accepted, "accepted_at": _now_iso()}
        for a in st.get("admin_drift_alerts", []):
            if a.get("agent_id") == aid and accepted == current:
                a["acknowledged"] = True
        _save_fleet(data_dir, st)
    return {"ok": True, "baseline": accepted, "drift": accepted != current}


def get_admin_drift_status(data_dir: Path, agent: dict[str, Any] | None = None) -> dict[str, Any]:
    with _LOCK:
        st = _load_fleet(data_dir)
    alerts = [a for a in st.get("admin_drift_alerts", []) if not a.get("acknowledged")]
    if not agent:
        return {"ok": True, "alerts": alerts}
    aid = str(agent.get("agent_id") or "")
    rec, cur = st.get("admin_baselines", {}).get(aid), _known_admins(agent)
    base = (rec or {}).get("admins") or []
    added = sorted(set(cur) - set(base)) if cur is not None and rec else []
    return {"ok": True, "scanned": cur is not None, "scanned_at": str(agent.get("local_admins_at") or ""), "baseline": base, "current": cur or [],
            "added": added, "drift": bool(added), "alerts": [a for a in alerts if a.get("agent_id") == aid]}


def build_account_action_script(os_kind: str, action: str, username: str, new_password: str = "") -> tuple[str, str] | tuple[None, dict[str, str]]:
    """(shell, script), or (None, why not as error_key and error). Every script fails when the account is not there or
    the change did not happen."""
    act = str(action or "").strip().lower()
    if act not in ("unlock", "disable", "enable", "reset_password"):
        return None, {"error": f"Unsupported account action '{act}'"}
    uname = str(username or "").strip()
    if not _SAFE_USER_RE.fullmatch(uname):
        return None, {"error_key": "localAdminErrUserName", "error": "This is not a valid account name."}
    pw = str(new_password or "")
    if act == "reset_password" and (len(pw) < 8 or re.search(r"[\x00-\x1f]", pw)):
        return None, {"error_key": "localAdminErrPwShort", "error": "The new password must have at least 8 characters."}
    kind = _os(os_kind)
    if kind == "windows":
        body = {
            "disable": "$u | Disable-LocalUser", "enable": "$u | Enable-LocalUser",
            # The lockout after wrong passwords; a disabled account stays disabled.
            "unlock": "$a = [ADSI](\"WinNT://$env:COMPUTERNAME/$n,user\")\nif ($a.InvokeGet('IsAccountLocked')) { $a.InvokeSet('IsAccountLocked', $false); $a.SetInfo() } else { Write-Output 'The account was not locked.' }",
            "reset_password": f"$u | Set-LocalUser -Password (ConvertTo-SecureString {ps_literal(pw)} -AsPlainText -Force)",
        }[act]
        return "powershell", (
            f"$ErrorActionPreference='Stop'\n$n = {ps_literal(uname)}\n$u = Get-LocalUser | Where-Object {{ $_.Name -eq $n }}\n"
            f"if (-not $u) {{ throw \"This computer has no local account named $n\" }}\n{body}\nWrite-Output 'OK:{act}'\n")
    head = f"U={shlex.quote(uname)}\nid -u -- \"$U\" >/dev/null 2>&1 || {{ echo \"This computer has no account named $U\" >&2; exit 1; }}\n"
    if kind == "macos":
        body = {
            "disable": 'pwpolicy -u "$U" -disableuser', "enable": 'pwpolicy -u "$U" -enableuser', "unlock": 'pwpolicy -u "$U" -enableuser',
            "reset_password": f'dscl . -passwd "/Users/$U" {shlex.quote(pw)}',
        }[act]
    else:
        body = {
            # Locking the password alone would leave SSH keys working, so the account also expires.
            "disable": 'if command -v usermod >/dev/null 2>&1; then usermod -L -e 1 -- "$U"; else passwd -l "$U"; fi',
            # An account that signs in with keys only has no password to unlock: the expiry is what counts.
            "enable": 'if command -v usermod >/dev/null 2>&1; then usermod -e "" -- "$U" && { usermod -U -- "$U" 2>/dev/null || echo "The account has no password; keys work again."; }; else passwd -u "$U"; fi',
            "unlock": 'if command -v faillock >/dev/null 2>&1; then faillock --user "$U" --reset; elif command -v pam_tally2 >/dev/null 2>&1; then pam_tally2 --user "$U" --reset; else echo "This system does not lock accounts after wrong passwords."; fi',
            "reset_password": f"printf '%s:%s\\n' \"$U\" {shlex.quote(pw)} | chpasswd",
        }[act]
    return "bash", head + f"{{ {body}; }} || exit 1\necho 'OK:{act}'\n"
