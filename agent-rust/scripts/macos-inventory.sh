CFG="/Library/Application Support/LAN-NOC/agent.json"
[ -f "$CFG" ] || CFG="/etc/lannoc-rmm/config.json"
SERVER="$(plutil -extract server raw -o - "$CFG" 2>/dev/null)"
TOKEN="$(plutil -extract agent_token raw -o - "$CFG" 2>/dev/null)"
PINHEX="$(plutil -extract pin_sha256 raw -o - "$CFG" 2>/dev/null | tr -cd '0-9a-fA-F')"
CURLPIN=""
if [ "${#PINHEX}" = 64 ]; then CURLPIN="-k --pinnedpubkey sha256//$(printf '%s' "$PINHEX" | xxd -r -p | base64)"; fi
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
  $RUN "$BREW" list --formula --installed-on-request --versions 2>/dev/null > /tmp/.lannoc-brew-f || $RUN "$BREW" list --formula --versions 2>/dev/null > /tmp/.lannoc-brew-f
  while read -r P V _; do [ -n "$P" ] && add "$P" "$V" "Homebrew" brew "brew:$P"; done < /tmp/.lannoc-brew-f
  $RUN "$BREW" list --cask --versions 2>/dev/null > /tmp/.lannoc-brew-c
  while read -r P V _; do [ -n "$P" ] && add "$P" "$V" "Homebrew cask" cask "cask:$P"; done < /tmp/.lannoc-brew-c
  rm -f /tmp/.lannoc-brew-f /tmp/.lannoc-brew-c
fi
FV="$(fdesetup status 2>/dev/null | head -n 1)"
case "$FV" in *"is On"*) ENC=encrypted ;; *"is Off"*) ENC=unencrypted ;; *) ENC=unknown ;; esac
BAT="$(pmset -g batt 2>/dev/null | grep -Eo '[0-9]+%' | head -n 1 | tr -d '%')"
[ -n "$BAT" ] || BAT=null
OSB="$(sw_vers -productName 2>/dev/null) $(sw_vers -productVersion 2>/dev/null) ($(sw_vers -buildVersion 2>/dev/null))"
OSB="$(printf '%s' "$OSB" | tr -cd 'A-Za-z0-9 .()_-')"
ADM=""; for u in $(dscl . -read /Groups/admin GroupMembership 2>/dev/null | sed 's/^GroupMembership://'); do ADM="${ADM:+$ADM,}\"$(jesc "$u")\""; done
if [ -n "$ADM" ]; then ADM="[$ADM]"; else ADM=null; fi
if [ -n "$SERVER" ] && [ -n "$TOKEN" ]; then
  printf '{"action":"report_inventory","local_admins":%s,"software":[%s],"encryption":{"status":"%s","method":"FileVault"},"os_build":"%s","hardware_health":{"disks":[],"battery_pct":%s,"battery_health":""}}' "$ADM" "$ITEMS" "$ENC" "$OSB" "$BAT" \
    | curl -fsS -m 30 $CURLPIN -X POST -H "Content-Type: application/json" -H "Authorization: Bearer $TOKEN" --data-binary @- "$SERVER/api/v56/rmm-agent/script-callback" >/dev/null || { echo "Could not report the inventory to LAN NOC" >&2; exit 1; }
fi
echo "Collected $N apps, FileVault=$ENC."
