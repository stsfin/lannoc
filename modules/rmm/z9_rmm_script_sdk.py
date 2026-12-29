"""The helper functions that are put in front of every script, and the custom fields filled into it."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from z9_common import KeyedError, ps_literal


# Certificate pin helpers for scripts that call back to the server (self-signed HTTPS, see z9_tls):
# a pin is the SHA-256 of the whole certificate or of its public key (SubjectPublicKeyInfo).
_WIN_PIN_CS = r"""using System; using System.Net; using System.Net.Security; using System.Security.Cryptography; using System.Security.Cryptography.X509Certificates; using System.Text;
public static class LanNocPin {
  static string pin = "";
  static int[] Tl(byte[] d, int i) { int n = d[i + 1], h = 2; if ((n & 0x80) != 0) { int k = n & 0x7f; n = 0; for (int j = 0; j < k; j++) n = (n << 8) | d[i + 2 + j]; h = 2 + k; } return new int[] { i + h, i + h + n }; }
  static string Hex(byte[] b) { StringBuilder s = new StringBuilder(); foreach (byte x in b) s.Append(x.ToString("x2")); return s.ToString(); }
  // A certificate the system trusts is accepted as before; one it does not trust only when it matches the pin.
  public static bool Ok(object o, X509Certificate c, X509Chain ch, SslPolicyErrors e) {
    if (e == SslPolicyErrors.None) return true;
    if (c == null || pin.Length != 64) return false;
    byte[] d = c.GetRawCertData();
    using (SHA256 sha = SHA256.Create()) {
      if (Hex(sha.ComputeHash(d)) == pin) return true;
      try { int s = Tl(d, Tl(d, 0)[0])[0]; if (d[s] == 0xA0) s = Tl(d, s)[1]; for (int i = 0; i < 5; i++) s = Tl(d, s)[1]; int t = Tl(d, s)[1]; byte[] k = new byte[t - s]; Array.Copy(d, s, k, 0, t - s); return Hex(sha.ComputeHash(k)) == pin; } catch { return false; }
    }
  }
  public static void Install(string p) { pin = (p ?? "").ToLowerInvariant(); ServicePointManager.SecurityProtocol = (SecurityProtocolType)3072; ServicePointManager.ServerCertificateValidationCallback = Ok; }
}"""

# Python callback poster for bash scripts: payload as argv[1], or on stdin when argv[1] is "-" (large inventories).
# Written without single quotes: it is passed to python3 -c inside single quotes.
_SH_CALLBACK_PY = (
    "import hashlib, http.client, json, os, re, ssl, sys, urllib.parse\n"
    "p = next((x for x in (\"/etc/lannoc-agent/config.json\", \"/etc/lannoc-rmm/config.json\", \"/Library/Application Support/LAN-NOC/agent.json\") if os.path.exists(x)), \"\")\n"
    "if not p: sys.exit(0)\n"
    "c = json.load(open(p))\n"
    "data = sys.stdin.read() if len(sys.argv) < 2 or sys.argv[1] == \"-\" else sys.argv[1]\n"
    "def pin_ok(d, q):\n"
    "    def tl(i):\n"
    "        n = d[i + 1]; h = 2\n"
    "        if n & 128: k = n & 127; n = int.from_bytes(d[i + 2:i + 2 + k], \"big\"); h = 2 + k\n"
    "        return i + h, i + h + n\n"
    "    if hashlib.sha256(d).hexdigest() == q: return True\n"
    "    try:\n"
    "        s = tl(tl(0)[0])[0]\n"
    "        if d[s] == 160: s = tl(s)[1]\n"
    "        for _ in range(5): s = tl(s)[1]\n"
    "        return hashlib.sha256(d[s:tl(s)[1]]).hexdigest() == q\n"
    "    except Exception:\n"
    "        return False\n"
    "u = urllib.parse.urlparse(c[\"server\"].rstrip(\"/\") + (os.environ.get(\"Z9_CB_PATH\") or \"/api/v56/rmm-agent/script-callback\"))\n"
    "pin = re.sub(\"[^0-9a-f]\", \"\", str(c.get(\"pin_sha256\") or \"\").lower())\n"
    "if u.scheme == \"https\":\n"
    "    ctx = ssl.create_default_context()\n"
    "    if len(pin) == 64: ctx.check_hostname = False; ctx.verify_mode = ssl.CERT_NONE\n"
    "    k = http.client.HTTPSConnection(u.hostname, u.port or 443, timeout=20, context=ctx)\n"
    "else:\n"
    "    k = http.client.HTTPConnection(u.hostname, u.port or 80, timeout=20)\n"
    "k.connect()\n"
    "if u.scheme == \"https\" and len(pin) == 64 and not pin_ok(k.sock.getpeercert(True), pin): sys.exit(\"TLS pin mismatch\")\n"
    "k.request(\"POST\", u.path, data.encode(), {\"Content-Type\": \"application/json\", \"Authorization\": \"Bearer \" + (c.get(\"agent_token\") or c.get(\"token\") or \"\")})\n"
    "r = k.getresponse(); r.read()\n"
    "if r.status >= 300: sys.exit(\"callback HTTP %d\" % r.status)\n"
)

# The shell SDK helpers on macOS: a stock Mac has no working python3 (its /usr/bin/python3 only offers to
# install the developer tools, with a dialog on the user's screen), so build the JSON in shell and send it
# with curl, pinned to the agent's certificate like the other macOS scripts. Variables are _LM_-prefixed so
# they don't clash with the user's script. Opens the `if` that the generic (python3) helpers close.
_SH_SDK_MAC = r"""if [ "$(uname -s 2>/dev/null)" = Darwin ]; then
_LM_CFG="/Library/Application Support/LAN-NOC/agent.json"; [ -f "$_LM_CFG" ] || _LM_CFG="/etc/lannoc-rmm/config.json"
_LM_SRV="$(plutil -extract server raw -o - "$_LM_CFG" 2>/dev/null)"
_LM_TOK="$(plutil -extract agent_token raw -o - "$_LM_CFG" 2>/dev/null || plutil -extract token raw -o - "$_LM_CFG" 2>/dev/null)"
_LM_PIN="$(plutil -extract pin_sha256 raw -o - "$_LM_CFG" 2>/dev/null | tr -cd '0-9a-fA-F')"
_LM_CURLPIN=""; [ "${#_LM_PIN}" = 64 ] && _LM_CURLPIN="-k --pinnedpubkey sha256//$(printf '%s' "$_LM_PIN" | xxd -r -p | base64)"
_lm_js() { printf '%s' "$1" | sed -e 's/\\/\\\\/g' -e 's/"/\\"/g' -e "s/$(printf '\t')/\\\\t/g" | awk 'NR>1{printf "\\n"}{printf "%s",$0}' | tr -d '\000-\010\013-\037'; }
_z9_cb() { _lm_b="${1:--}"; [ "$_lm_b" = "-" ] && _lm_b="$(cat)"; [ -n "$_LM_SRV" ] || return 0
printf '%s' "$_lm_b" | curl -fsS -m 20 $_LM_CURLPIN -K /dev/fd/3 -H 'Content-Type: application/json' --data-binary @- "${_LM_SRV%/}${Z9_CB_PATH:-/api/v56/rmm-agent/script-callback}" 3<<Z9_AUTH >/dev/null
header = "Authorization: Bearer $_LM_TOK"
Z9_AUTH
}
rmm_alert() { _z9_cb "{\"action\":\"alert\",\"title\":\"$(_lm_js "$1")\",\"message\":\"$(_lm_js "${2:-}")\",\"severity\":\"$(_lm_js "${3:-warn}")\"}"; }
rmm_log() { _z9_cb "{\"action\":\"log\",\"message\":\"$(_lm_js "$1")\"}"; }
rmm_set_field() { _z9_cb "{\"action\":\"set_field\",\"name\":\"$(_lm_js "$1")\",\"value\":\"$(_lm_js "$2")\"}"; }
rmm_create_ticket() { _z9_cb "{\"action\":\"create_ticket\",\"subject\":\"$(_lm_js "$1")\",\"description\":\"$(_lm_js "${2:-}")\",\"priority\":\"$(_lm_js "${3:-normal}")\"}"; }
rmm_upload_artifact() { _z9_cb "{\"action\":\"upload_artifact\",\"name\":\"$(_lm_js "$1")\",\"content\":\"$(_lm_js "$2")\"}"; }
"""

# macOS shell scripts (no python): curl flags for the server, with the agent's public-key pin when it has one.
_MAC_CFG_SH = r"""CFG="/Library/Application Support/LAN-NOC/agent.json"
[ -f "$CFG" ] || CFG="/etc/lannoc-rmm/config.json"
SERVER="$(plutil -extract server raw -o - "$CFG" 2>/dev/null)"
TOKEN="$(plutil -extract agent_token raw -o - "$CFG" 2>/dev/null)"
PINHEX="$(plutil -extract pin_sha256 raw -o - "$CFG" 2>/dev/null | tr -cd '0-9a-fA-F')"
CURLPIN=""
if [ "${#PINHEX}" = 64 ]; then CURLPIN="-k --pinnedpubkey sha256//$(printf '%s' "$PINHEX" | xxd -r -p | base64)"; fi
# Sends the report on its input. curl reads the token from a file: every user of the Mac sees the arguments of a program.
z9_report() {
  curl -fsS -m 30 $CURLPIN -K /dev/fd/3 -H "Content-Type: application/json" --data-binary @- "$SERVER/api/v56/rmm-agent/script-callback" 3<<Z9_AUTH
header = "Authorization: Bearer $TOKEN"
Z9_AUTH
}
"""


def build_script_preamble(shell: str, variables: dict[str, Any] | None = None) -> str:
    """Build zero-dependency RMM Scripting SDK helper preamble + sanitized runtime variables."""
    sh = (shell or "bash").strip().lower()
    vars_dict = variables if isinstance(variables, dict) else {}
    safe_vars: list[tuple[str, str]] = []
    for k, v in list(vars_dict.items())[:32]:
        kn = re.sub(r"[^A-Za-z0-9_]", "_", str(k or "").strip()).upper()[:48]
        if kn and kn[0].isalpha():
            safe_vars.append((kn, str(v if v is not None else "")[:512]))

    if sh == "powershell":
        var_lines = []
        for kn, kv in safe_vars:
            var_lines.append(f"$env:Z9_VAR_{kn} = $env:LANNOC_VAR_{kn} = {ps_literal(kv)}; ${kn} = {ps_literal(kv)}")
        vars_block = "\n".join(var_lines)
        return (
            "# --- LAN NOC RMM Scripting SDK (Auto-Injected) ---\n"
            "$script:_lmCfg = $null\n"
            "foreach ($_lmP in @('C:\\ProgramData\\LAN-NOC-Agent\\config.json','C:\\ProgramData\\LAN-NOC\\agent.json')) { if (Test-Path $_lmP) { $script:_lmCfg = Get-Content $_lmP -Raw | ConvertFrom-Json; break } }\n"
            "$script:_lmPin = if ($script:_lmCfg) { ('' + $script:_lmCfg.pin_sha256) -replace '[^0-9a-fA-F]', '' } else { '' }\n"
            "if ($script:_lmPin.Length -eq 64) { try { if (-not ('LanNocPin' -as [type])) { Add-Type -TypeDefinition @'\n" + _WIN_PIN_CS + "\n'@ }; [LanNocPin]::Install($script:_lmPin) } catch {} }\n"
            # $Path lets built-in tools (log tail, containers, registry) post to their own callback with the same config and pin.
            "function Invoke-RmmCallback([hashtable]$Payload, [string]$Path = '/api/v56/rmm-agent/script-callback') {\n"
            "  if (-not $script:_lmCfg) { return }\n"
            "  Invoke-RestMethod -Uri (('' + $script:_lmCfg.server).TrimEnd('/') + $Path) -Method Post -Headers @{ Authorization = \"Bearer $($script:_lmCfg.agent_token)\" } -ContentType 'application/json; charset=utf-8' -Body ([System.Text.Encoding]::UTF8.GetBytes(($Payload | ConvertTo-Json -Depth 6 -Compress))) -TimeoutSec 25 | Out-Null\n"
            "}\n"
            "function Rmm-Alert([string]$Title, [string]$Message='', [string]$Severity='warn', [switch]$Clear) { Invoke-RmmCallback @{ action = $(if($Clear){'clear_alert'}else{'alert'}); title=$Title; message=$Message; severity=$Severity } }\n"
            "function Rmm-Log([string]$Message) { Invoke-RmmCallback @{ action='log'; message=$Message } }\n"
            "function Rmm-SetCustomField([string]$Name, [string]$Value) { Invoke-RmmCallback @{ action='set_field'; name=$Name; value=$Value } }\n"
            "function Rmm-CreateTicket([string]$Subject, [string]$Description='', [string]$Priority='normal') { Invoke-RmmCallback @{ action='create_ticket'; subject=$Subject; description=$Description; priority=$Priority } }\n"
            "function Rmm-UploadArtifact([string]$Name, [string]$Content) { Invoke-RmmCallback @{ action='upload_artifact'; name=$Name; content=$Content } }\n"
            + (vars_block + "\n" if vars_block else "")
            + "# --- User Script ---\n"
        )

    # Bash / sh helper preamble
    var_lines = []
    for kn, kv in safe_vars:
        esc_v = kv.replace("'", "'\"'\"'")
        var_lines.append(f"export Z9_VAR_{kn}='{esc_v}' LANNOC_VAR_{kn}='{esc_v}'; {kn}='{esc_v}'")
    vars_block = "\n".join(var_lines)
    return (
        "# --- LAN NOC RMM Scripting SDK (Auto-Injected) ---\n"
        # Linux (Rust agent) and the Python agent: python3, which honours the certificate pin. Macs: curl (_SH_SDK_MAC). `_z9_cb -` reads stdin.
        + _SH_SDK_MAC +
        "else\n"
        "_Z9_CB_PY='" + _SH_CALLBACK_PY + "'\n"
        "_z9_cb() { python3 -c \"$_Z9_CB_PY\" \"${1:--}\"; }\n"
        "rmm_alert() { _z9_cb \"$(python3 -c 'import json,sys; print(json.dumps({\"action\":\"alert\",\"title\":sys.argv[1],\"message\":sys.argv[2],\"severity\":sys.argv[3]}))' \"$1\" \"${2:-}\" \"${3:-warn}\")\"; }\n"
        "rmm_log() { _z9_cb \"$(python3 -c 'import json,sys; print(json.dumps({\"action\":\"log\",\"message\":sys.argv[1]}))' \"$1\")\"; }\n"
        "rmm_set_field() { _z9_cb \"$(python3 -c 'import json,sys; print(json.dumps({\"action\":\"set_field\",\"name\":sys.argv[1],\"value\":sys.argv[2]}))' \"$1\" \"$2\")\"; }\n"
        "rmm_create_ticket() { _z9_cb \"$(python3 -c 'import json,sys; print(json.dumps({\"action\":\"create_ticket\",\"subject\":sys.argv[1],\"description\":sys.argv[2],\"priority\":sys.argv[3]}))' \"$1\" \"${2:-}\" \"${3:-normal}\")\"; }\n"
        "rmm_upload_artifact() { _z9_cb \"$(python3 -c 'import json,sys; print(json.dumps({\"action\":\"upload_artifact\",\"name\":sys.argv[1],\"content\":sys.argv[2]}))' \"$1\" \"$2\")\"; }\n"
        "fi\n"
        + (vars_block + "\n" if vars_block else "")
        + "# --- User Script ---\n"
    )


def _fill_custom_field_placeholders(data_dir: Path, agent_id: str, customer_id: str, script: str) -> tuple[str, bool]:
    """Replace {{asset.<key>}} / {{customer.<key>}} with the endpoint's and its customer's custom field values (27.5).

    Returns the filled script and whether a secret field was used, so the console can show the script as typed."""
    if "{{asset." not in script and "{{customer." not in script:
        return script, False
    try:
        import z9_custom_fields as _psa
        a_res = _psa.get_custom_field_values(data_dir, "asset", agent_id, redact_secrets=False)
        c_res = _psa.get_custom_field_values(data_dir, "customer", customer_id, redact_secrets=False) if customer_id else {}
        _psa.refuse_unreadable(script, a_res, c_res)
        asset_vals = a_res.get("values") or {}
        cust_vals = c_res.get("values") or {}
        secret_keys = {("asset", d.get("key")) for d in (a_res.get("defs") or []) if d.get("field_type") == "secret"}
        secret_keys |= {("customer", d.get("key")) for d in (c_res.get("defs") or []) if d.get("field_type") == "secret"}
        used_secret = any(f"{{{{{sc}.{k}}}}}" in script for sc, k in secret_keys)
        return _psa.substitute_script_variables(script, {}, asset_vals, cust_vals), used_secret
    except KeyedError:
        raise
    except Exception:
        return script, False
