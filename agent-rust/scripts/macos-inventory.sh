CFG="/Library/Application Support/LAN-NOC/agent.json"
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
jesc() { printf '%s' "$1" | sed -e 's/\\/\\\\/g' -e 's/"/\\"/g' | tr -d '\000-\037'; }
ITEMS=""; N=0
add() { [ -n "$ITEMS" ] && ITEMS="$ITEMS,"; ITEMS="$ITEMS{\"name\":\"$(jesc "$1")\",\"version\":\"$(jesc "$2")\",\"publisher\":\"$(jesc "$3")\",\"source\":\"$4\",\"uid\":\"$(jesc "$5")\"}"; N=$((N+1)); }
for app in /Applications/*.app /Applications/*/*.app; do
  [ -d "$app" ] || continue
  case "$app" in */Contents/*) continue ;; esac
  PL="$app/Contents/Info.plist"
  NAME="$(plutil -extract CFBundleName raw -o - "$PL" 2>/dev/null)"; [ -n "$NAME" ] || NAME="$(basename "$app" .app)"
  VER="$(plutil -extract CFBundleShortVersionString raw -o - "$PL" 2>/dev/null)"
  BID="$(plutil -extract CFBundleIdentifier raw -o - "$PL" 2>/dev/null)"
  PUB=""; case "$BID" in com.apple.*) PUB="Apple" ;; esac
  add "$NAME" "$VER" "$PUB" app "app:$app"
done
BREW=""; for b in /opt/homebrew/bin/brew /usr/local/bin/brew; do [ -x "$b" ] && BREW="$b" && break; done
if [ -n "$BREW" ]; then
  OWNER="$(stat -f %Su "$(dirname "$BREW")" 2>/dev/null)"
  if [ "$(id -u)" = 0 ] && [ -n "$OWNER" ] && [ "$OWNER" != root ]; then RUN="sudo -u $OWNER -H"; else RUN=""; fi
  L="$($RUN "$BREW" list --formula --installed-on-request --versions 2>/dev/null)" || L="$($RUN "$BREW" list --formula --versions 2>/dev/null)"
  while read -r P V _; do [ -n "$P" ] && add "$P" "$V" "Homebrew" brew "brew:$P"; done <<EOF_F
$L
EOF_F
  L="$($RUN "$BREW" list --cask --versions 2>/dev/null)"
  while read -r P V _; do [ -n "$P" ] && add "$P" "$V" "Homebrew cask" cask "cask:$P"; done <<EOF_C
$L
EOF_C
fi
FV="$(fdesetup status 2>/dev/null | head -n 1)"
case "$FV" in *"is On"*) ENC=encrypted ;; *"is Off"*) ENC=unencrypted ;; *) ENC=unknown ;; esac
BAT="$(pmset -g batt 2>/dev/null | grep -Eo '[0-9]+%' | head -n 1 | tr -d '%')"
[ -n "$BAT" ] || BAT=null
# yn <text> <pattern that means yes> <pattern that means no>: anything else is not known.
yn() { if printf '%s' "$1" | grep -Eq "$2"; then echo true; elif printf '%s' "$1" | grep -Eq "$3"; then echo false; else echo null; fi; }
SIP="$(yn "$(csrutil status 2>/dev/null | head -n 1)" 'status: enabled' 'status: disabled')"
GK="$(yn "$(spctl --status 2>&1)" 'assessments enabled' 'assessments disabled')"
FW="$(yn "$(/usr/libexec/ApplicationFirewall/socketfilterfw --getglobalstate 2>/dev/null)" 'State = [12]|is enabled' 'State = 0|is disabled')"
MDMS="$(profiles status -type enrollment 2>/dev/null)"
MDM="$(yn "$MDMS" 'MDM enrollment: Yes' 'MDM enrollment: No')"
MDMV="$(printf '%s\n' "$MDMS" | sed -n 's#^MDM server: *https*://\([^/:]*\).*#\1#p' | head -n 1 | tr -cd 'A-Za-z0-9.-')"
OSB="$(sw_vers -productName 2>/dev/null) $(sw_vers -productVersion 2>/dev/null) ($(sw_vers -buildVersion 2>/dev/null))"
OSB="$(printf '%s' "$OSB" | tr -cd 'A-Za-z0-9 .()_-')"
ADM=""; for u in $(dscl . -read /Groups/admin GroupMembership 2>/dev/null | sed 's/^GroupMembership://'); do ADM="${ADM:+$ADM,}\"$(jesc "$u")\""; done
if [ -n "$ADM" ]; then ADM="[$ADM]"; else ADM=null; fi
if [ -n "$SERVER" ] && [ -n "$TOKEN" ]; then
  printf '{"action":"report_inventory","local_admins":%s,"software":[%s],"encryption":{"status":"%s","method":"FileVault"},"os_build":"%s","hardware_health":{"disks":[],"battery_pct":%s,"battery_health":""},"posture":{"sip_enabled":%s,"gatekeeper_enabled":%s,"firewall_enabled":%s,"mdm_enrolled":%s,"mdm_vendor":"%s"}}' "$ADM" "$ITEMS" "$ENC" "$OSB" "$BAT" "$SIP" "$GK" "$FW" "$MDM" "$MDMV" \
    | z9_report >/dev/null || { echo "Could not report the inventory to LAN NOC" >&2; exit 1; }
fi
echo "Collected $N apps, FileVault=$ENC, SIP=$SIP, Gatekeeper=$GK, firewall=$FW, MDM=$MDM."
