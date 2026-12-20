# --- LAN NOC RMM Scripting SDK (Auto-Injected) ---
if [ "$(uname -s 2>/dev/null)" = Darwin ]; then
_LM_CFG="/Library/Application Support/LAN-NOC/agent.json"; [ -f "$_LM_CFG" ] || _LM_CFG="/etc/lannoc-rmm/config.json"
_LM_SRV="$(plutil -extract server raw -o - "$_LM_CFG" 2>/dev/null)"
_LM_TOK="$(plutil -extract agent_token raw -o - "$_LM_CFG" 2>/dev/null || plutil -extract token raw -o - "$_LM_CFG" 2>/dev/null)"
_LM_PIN="$(plutil -extract pin_sha256 raw -o - "$_LM_CFG" 2>/dev/null | tr -cd '0-9a-fA-F')"
_LM_CURLPIN=""; [ "${#_LM_PIN}" = 64 ] && _LM_CURLPIN="-k --pinnedpubkey sha256//$(printf '%s' "$_LM_PIN" | xxd -r -p | base64)"
_lm_js() { printf '%s' "$1" | sed -e 's/\\/\\\\/g' -e 's/"/\\"/g' -e "s/$(printf '\t')/\\\\t/g" | awk 'NR>1{printf "\\n"}{printf "%s",$0}' | tr -d '\000-\010\013-\037'; }
_lannoc_cb() { _lm_b="${1:--}"; [ "$_lm_b" = "-" ] && _lm_b="$(cat)"; [ -n "$_LM_SRV" ] || return 0; curl -fsS -m 20 $_LM_CURLPIN -H "Authorization: Bearer $_LM_TOK" -H 'Content-Type: application/json' --data-binary "$_lm_b" "${_LM_SRV%/}${LANNOC_CB_PATH:-/api/v56/rmm-agent/script-callback}" >/dev/null; }
rmm_alert() { _lannoc_cb "{\"action\":\"alert\",\"title\":\"$(_lm_js "$1")\",\"message\":\"$(_lm_js "${2:-}")\",\"severity\":\"$(_lm_js "${3:-warn}")\"}"; }
rmm_log() { _lannoc_cb "{\"action\":\"log\",\"message\":\"$(_lm_js "$1")\"}"; }
rmm_set_field() { _lannoc_cb "{\"action\":\"set_field\",\"name\":\"$(_lm_js "$1")\",\"value\":\"$(_lm_js "$2")\"}"; }
rmm_create_ticket() { _lannoc_cb "{\"action\":\"create_ticket\",\"subject\":\"$(_lm_js "$1")\",\"description\":\"$(_lm_js "${2:-}")\",\"priority\":\"$(_lm_js "${3:-normal}")\"}"; }
rmm_upload_artifact() { _lannoc_cb "{\"action\":\"upload_artifact\",\"name\":\"$(_lm_js "$1")\",\"content\":\"$(_lm_js "$2")\"}"; }
else
_LANNOC_CB_PY='import hashlib, http.client, json, os, re, ssl, sys, urllib.parse
p = next((x for x in ("/etc/lannoc-agent/config.json", "/etc/lannoc-rmm/config.json", "/Library/Application Support/LAN-NOC/agent.json") if os.path.exists(x)), "")
if not p: sys.exit(0)
c = json.load(open(p))
data = sys.stdin.read() if len(sys.argv) < 2 or sys.argv[1] == "-" else sys.argv[1]
def pin_ok(d, q):
    def tl(i):
        n = d[i + 1]; h = 2
        if n & 128: k = n & 127; n = int.from_bytes(d[i + 2:i + 2 + k], "big"); h = 2 + k
        return i + h, i + h + n
    if hashlib.sha256(d).hexdigest() == q: return True
    try:
        s = tl(tl(0)[0])[0]
        if d[s] == 160: s = tl(s)[1]
        for _ in range(5): s = tl(s)[1]
        return hashlib.sha256(d[s:tl(s)[1]]).hexdigest() == q
    except Exception:
        return False
u = urllib.parse.urlparse(c["server"].rstrip("/") + (os.environ.get("LANNOC_CB_PATH") or "/api/v56/rmm-agent/script-callback"))
pin = re.sub("[^0-9a-f]", "", str(c.get("pin_sha256") or "").lower())
if u.scheme == "https":
    ctx = ssl.create_default_context()
    if len(pin) == 64: ctx.check_hostname = False; ctx.verify_mode = ssl.CERT_NONE
    k = http.client.HTTPSConnection(u.hostname, u.port or 443, timeout=20, context=ctx)
else:
    k = http.client.HTTPConnection(u.hostname, u.port or 80, timeout=20)
k.connect()
if u.scheme == "https" and len(pin) == 64 and not pin_ok(k.sock.getpeercert(True), pin): sys.exit("TLS pin mismatch")
k.request("POST", u.path, data.encode(), {"Content-Type": "application/json", "Authorization": "Bearer " + (c.get("agent_token") or c.get("token") or "")})
r = k.getresponse(); r.read()
if r.status >= 300: sys.exit("callback HTTP %d" % r.status)
'
_lannoc_cb() { python3 -c "$_LANNOC_CB_PY" "${1:--}"; }
rmm_alert() { _lannoc_cb "$(python3 -c 'import json,sys; print(json.dumps({"action":"alert","title":sys.argv[1],"message":sys.argv[2],"severity":sys.argv[3]}))' "$1" "${2:-}" "${3:-warn}")"; }
rmm_log() { _lannoc_cb "$(python3 -c 'import json,sys; print(json.dumps({"action":"log","message":sys.argv[1]}))' "$1")"; }
rmm_set_field() { _lannoc_cb "$(python3 -c 'import json,sys; print(json.dumps({"action":"set_field","name":sys.argv[1],"value":sys.argv[2]}))' "$1" "$2")"; }
rmm_create_ticket() { _lannoc_cb "$(python3 -c 'import json,sys; print(json.dumps({"action":"create_ticket","subject":sys.argv[1],"description":sys.argv[2],"priority":sys.argv[3]}))' "$1" "${2:-}" "${3:-normal}")"; }
rmm_upload_artifact() { _lannoc_cb "$(python3 -c 'import json,sys; print(json.dumps({"action":"upload_artifact","name":sys.argv[1],"content":sys.argv[2]}))' "$1" "$2")"; }
fi
# --- User Script ---
python3 - <<'PYSCAN' | _lannoc_cb -
import json, re, shutil, subprocess, sys
updates = []
if shutil.which("apt"):
    subprocess.run(["apt-get", "update", "-qq"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=90)
    out = subprocess.check_output(["apt", "list", "--upgradable"], text=True, stderr=subprocess.DEVNULL, timeout=60)
    for line in out.splitlines():
        if "/" not in line or line.startswith("Listing"):
            continue
        m = re.match(r"^([^/\s]+)/(\S+)\s+(\S+)\s+\S+\s+\[upgradable from:\s*([^\]]+)\]", line)
        if m:
            pkg, repo, avail_v, cur_v = m.groups()
            sev = "security" if "security" in repo.lower() else "recommended"
            updates.append({"id": pkg, "name": pkg, "current_version": cur_v, "available_version": avail_v, "severity": sev, "source": "apt"})
elif shutil.which("dnf") or shutil.which("yum"):
    pm = "dnf" if shutil.which("dnf") else "yum"
    p = subprocess.run([pm, "-q", "check-update"], text=True, capture_output=True, timeout=90)
    for line in (p.stdout or "").splitlines():
        parts = line.split()
        if len(parts) >= 3 and "." in parts[0] and not parts[0].startswith(("Obsoleting", "Security")):
            pkg = parts[0].rsplit(".", 1)[0]
            updates.append({"id": pkg, "name": pkg, "current_version": "", "available_version": parts[1], "severity": "recommended", "source": pm})
elif shutil.which("apk"):
    subprocess.run(["apk", "update"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
    out = subprocess.check_output(["apk", "list", "-u"], text=True, stderr=subprocess.DEVNULL, timeout=60)
    for line in out.splitlines():
        parts = line.split()
        if parts:
            pkg = re.sub(r"-[0-9].*$", "", parts[0])
            updates.append({"id": pkg, "name": parts[0], "current_version": "", "available_version": parts[0], "severity": "recommended", "source": "apk"})
elif shutil.which("zypper"):
    out = subprocess.check_output(["zypper", "--non-interactive", "list-updates"], text=True, stderr=subprocess.DEVNULL, timeout=90)
    for line in out.splitlines():
        cols = [c.strip() for c in line.split("|")]
        if len(cols) >= 5 and cols[0] == "v":
            updates.append({"id": cols[2], "name": cols[2], "current_version": cols[3], "available_version": cols[4], "severity": "recommended", "source": "zypper"})
elif shutil.which("pacman"):
    cmd = ["checkupdates"] if shutil.which("checkupdates") else ["pacman", "-Qu"]
    p = subprocess.run(cmd, text=True, capture_output=True, timeout=60)
    for line in (p.stdout or "").splitlines():
        parts = line.split()
        if len(parts) >= 4 and parts[2] == "->":
            updates.append({"id": parts[0], "name": parts[0], "current_version": parts[1], "available_version": parts[3], "severity": "recommended", "source": "pacman"})
if shutil.which("flatpak"):
    p = subprocess.run(["flatpak", "remote-ls", "--updates", "--columns=application,version"], text=True, capture_output=True, timeout=60)
    for line in (p.stdout or "").splitlines():
        cols = line.split("\t")
        if cols and cols[0].strip():
            app = cols[0].strip()
            updates.append({"id": "flatpak:" + app, "name": app, "current_version": "", "available_version": cols[1].strip() if len(cols) > 1 else "", "severity": "recommended", "source": "flatpak"})
if shutil.which("snap"):
    p = subprocess.run(["snap", "refresh", "--list"], text=True, capture_output=True, timeout=60)
    for line in (p.stdout or "").splitlines()[1:]:
        cols = line.split()
        if len(cols) >= 2:
            updates.append({"id": "snap:" + cols[0], "name": cols[0], "current_version": "", "available_version": cols[1], "severity": "recommended", "source": "snap"})
print(json.dumps({"action": "report_updates", "updates": updates[:250]}))
sys.stderr.write(f"Found {len(updates)} available update(s).\n")
PYSCAN
