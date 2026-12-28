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
python3 - <<'PYINV' | _lannoc_cb -
import glob, json, os, shutil, subprocess, sys
def run(cmd):
    try: return subprocess.check_output(cmd, text=True, stderr=subprocess.DEVNULL)
    except Exception: return ""
sw = []
if shutil.which("dpkg-query"):
    manual = set(run(["apt-mark", "showmanual"]).split()) if shutil.which("apt-mark") else set()
    for ln in run(["dpkg-query", "-W", "-f=${Package}\t${Version}\t${db:Status-Abbrev}\t${Maintainer}\t${source:Package}\n"]).splitlines():
        p = ln.split("\t")
        if len(p) < 3 or not p[2].startswith("ii") or (manual and p[0] not in manual): continue
        sw.append({"name": p[0], "version": p[1], "publisher": (p[3] if len(p) > 3 else "").split("<")[0].strip(), "source": "dpkg", "uid": "dpkg:" + p[0], "source_package": p[4].strip() if len(p) > 4 else ""})
elif shutil.which("rpm"):
    user = set(run(["dnf", "repoquery", "--userinstalled", "--qf", "%{name}"]).split()) if shutil.which("dnf") else set()
    for ln in run(["rpm", "-qa", "--qf", "%{NAME}\t%{VERSION}-%{RELEASE}\t%{VENDOR}\t%{INSTALLTIME:date}\n"]).splitlines():
        p = ln.split("\t")
        if len(p) < 2 or (user and p[0] not in user) or p[0].startswith("gpg-pubkey"): continue
        sw.append({"name": p[0], "version": p[1], "publisher": p[2] if len(p) > 2 and p[2] != "(none)" else "", "installed": p[3] if len(p) > 3 else "", "source": "rpm", "uid": "rpm:" + p[0]})
elif shutil.which("apk"):
    world = set(open("/etc/apk/world").read().split()) if os.path.exists("/etc/apk/world") else set()
    for ln in run(["apk", "info", "-v"]).splitlines():
        m = ln.rsplit("-", 2)
        if len(m) == 3 and (not world or m[0] in world):
            sw.append({"name": m[0], "version": m[1] + "-" + m[2], "source": "apk", "uid": "apk:" + m[0]})
elif shutil.which("pacman"):
    for ln in run(["pacman", "-Qe"]).splitlines():
        p = ln.split()
        if len(p) >= 2:
            sw.append({"name": p[0], "version": p[1], "source": "pacman", "uid": "pacman:" + p[0]})
if shutil.which("flatpak"):
    for ln in run(["flatpak", "list", "--app", "--columns=application,version"]).splitlines():
        p = ln.split("\t")
        if p and p[0].strip():
            app = p[0].strip()
            sw.append({"name": app, "version": p[1].strip() if len(p) > 1 else "", "source": "flatpak", "uid": "flatpak:" + app})
if shutil.which("snap"):
    for ln in run(["snap", "list"]).splitlines()[1:]:
        p = ln.split()
        if len(p) >= 2:
            sw.append({"name": p[0], "version": p[1], "source": "snap", "uid": "snap:" + p[0]})
sw.sort(key=lambda x: x["name"].lower())
enc = {"status": "unencrypted", "method": "LUKS"}
if "crypto_LUKS" in run(["lsblk", "-o", "FSTYPE"]): enc["status"] = "encrypted"
bat_pct = None
for cap in glob.glob("/sys/class/power_supply/BAT*/capacity"):
    try: bat_pct = int(open(cap).read().strip()); break
    except Exception: pass
osb = ""
try:
    for ln in open("/etc/os-release"):
        if ln.startswith("PRETTY_NAME="): osb = ln.split("=", 1)[1].strip().strip(chr(34))
except Exception: pass
osb = (osb + " · kernel " + os.uname().release).strip(" ·")
disks = []
if shutil.which("smartctl"):
    try:
        sc = json.loads(run(["smartctl", "--scan-open", "-j"]) or "{}")
        for dev in (sc.get("devices") or [])[:12]:
            dname = dev.get("name") or ""
            if not dname: continue
            raw = run(["smartctl", "-j", "-H", "-A", "-i", dname])
            if not raw: continue
            info = json.loads(raw)
            passed = (info.get("smart_status") or {}).get("passed")
            health = "Healthy" if passed is True else ("Failed" if passed is False else "Unknown")
            nvme = info.get("nvme_smart_health_information_log") or {}
            wear = nvme.get("percentage_used")
            temp = (info.get("temperature") or {}).get("current") or nvme.get("temperature")
            poh = (info.get("power_on_time") or {}).get("hours") or nvme.get("power_on_hours")
            errs = nvme.get("media_errors")
            if wear is None:
                for a in ((info.get("ata_smart_attributes") or {}).get("table") or []):
                    aid = a.get("id")
                    if aid in (177, 231, 233) and isinstance(a.get("value"), int):
                        wear = max(0, min(100, 100 - int(a["value"])))
                    elif aid == 5 and isinstance((a.get("raw") or {}).get("value"), int):
                        errs = int(a["raw"]["value"])
            sz = (info.get("user_capacity") or {}).get("bytes")
            rot = info.get("rotation_rate")
            media = "HDD" if (isinstance(rot, int) and rot > 0) else ("SSD" if (rot == 0 or "nvme" in dname) else "")
            disks.append({
                "model": str(info.get("model_name") or dname)[:80],
                "serial": str(info.get("serial_number") or "")[:48],
                "health": health, "media": media,
                "bus": "NVMe" if "nvme" in dname else str((info.get("device") or {}).get("protocol") or "")[:16],
                "size_gb": round(float(sz) / (1024**3), 1) if sz else None,
                "wear_pct": wear, "temp_c": temp, "power_on_hours": poh, "read_errors": errs,
            })
    except Exception: pass
def admins():
    # root, and everyone a sudo rule names, with the members of the groups in those rules.
    import grp, pwd, re
    users = pwd.getpwall()
    found, groups, alias, text = set(u.pw_name for u in users if u.pw_uid == 0), set(), {}, ""
    for f in ["/etc/sudoers"] + sorted(x for x in glob.glob("/etc/sudoers.d/*") if "." not in os.path.basename(x) and not x.endswith("~")):
        try: text += open(f, errors="replace").read() + "\n"
        except OSError: pass
    if not text: groups = {"sudo", "wheel", "admin"}
    for ln in text.replace("\\\n", " ").splitlines():
        ln = re.sub(r"(^|\s)#(?!\d).*", "", ln).strip()
        m = re.match(r"User_Alias\s+(.*)", ln)
        if m:
            for part in m.group(1).split(":"):
                k, _, v = part.partition("=")
                alias[k.strip()] = [x.strip() for x in v.split(",")]
        elif "=" in ln and not re.match(r"(Defaults|\w+_Alias)\b", ln):
            who = re.match(r"((?:\\.|[^\s,\\])+(?:\s*,\s*(?:\\.|[^\s,\\])+)*)\s", ln)
            for w in (re.split(r"\s*,\s*", who.group(1)) if who else []):
                for x in alias.get(w, [w]):
                    x = re.sub(r"\\(.)", r"\1", x)
                    if x.startswith("%"): groups.add(x[1:])
                    elif x and not x.startswith("!"): found.add(x)
    for g in groups:
        try: e = grp.getgrnam(g)
        except KeyError:
            if text: found.add("%" + g)
            continue
        found.update(e.gr_mem)
        found.update(u.pw_name for u in users if u.pw_gid == e.gr_gid)
    return sorted(found)
try: adm = admins()
except Exception: adm = None
print(json.dumps({"action": "report_inventory", "local_admins": adm, "software": sw[:1500], "encryption": enc, "os_build": osb, "hardware_health": {"disks": disks, "battery_pct": bat_pct, "battery_health": "ok" if bat_pct is not None else ""}}))
sys.stderr.write("Collected %d packages, encryption=%s.\n" % (len(sw), enc["status"]))
PYINV
