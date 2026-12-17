CFG="/Library/Application Support/LAN-NOC/agent.json"
[ -f "$CFG" ] || CFG="/etc/lannoc-rmm/config.json"
SERVER="$(plutil -extract server raw -o - "$CFG" 2>/dev/null)"
TOKEN="$(plutil -extract agent_token raw -o - "$CFG" 2>/dev/null)"
PINHEX="$(plutil -extract pin_sha256 raw -o - "$CFG" 2>/dev/null | tr -cd '0-9a-fA-F')"
CURLPIN=""
if [ "${#PINHEX}" = 64 ]; then CURLPIN="-k --pinnedpubkey sha256//$(printf '%s' "$PINHEX" | xxd -r -p | base64)"; fi
jesc() { printf '%s' "$1" | sed -e 's/\\/\\\\/g' -e 's/"/\\"/g' | tr -d '\000-\037'; }
ITEMS=""
add() { [ -n "$ITEMS" ] && ITEMS="$ITEMS,"; ITEMS="$ITEMS{\"id\":\"$(jesc "$1")\",\"name\":\"$(jesc "$2")\",\"current_version\":\"$(jesc "$3")\",\"available_version\":\"$(jesc "$4")\",\"severity\":\"$5\",\"source\":\"$6\"}"; }
SU="$(softwareupdate -l 2>&1)"
LABEL=""
while IFS= read -r line; do
  case "$line" in
    *"* Label: "*) LABEL="${line#*Label: }" ;;
    *"Title: "*)
      if [ -n "$LABEL" ]; then
        TITLE="$(printf '%s' "$line" | sed -E 's/^[[:space:]]*Title: ([^,]*).*/\1/')"
        VER="$(printf '%s' "$line" | sed -nE 's/.*Version: ([^,]*).*/\1/p')"
        case "$line" in *"Recommended: YES"*) SEV=recommended ;; *) SEV=optional ;; esac
        case "$TITLE" in *Security*|*XProtect*|*"Background Task"*) SEV=security ;; esac
        add "$LABEL" "$TITLE" "" "$VER" "$SEV" "softwareupdate"
        LABEL=""
      fi ;;
  esac
done <<EOF_SU
$SU
EOF_SU
BREW=""; for b in /opt/homebrew/bin/brew /usr/local/bin/brew; do [ -x "$b" ] && BREW="$b" && break; done
if [ -n "$BREW" ]; then
  OWNER="$(stat -f %Su "$(dirname "$BREW")" 2>/dev/null)"
  if [ "$(id -u)" = 0 ] && [ -n "$OWNER" ] && [ "$OWNER" != root ]; then RUN="sudo -u $OWNER -H"; else RUN=""; fi
  $RUN "$BREW" outdated --verbose 2>/dev/null | while IFS= read -r line; do printf '%s\n' "$line"; done > /tmp/.lannoc-brew-outdated 2>/dev/null
  while IFS= read -r line; do
    # "name (1.2.3) < 1.2.4"  or  "name (1.0, 1.1) != 2.0"
    PKG="${line%% *}"; CUR="$(printf '%s' "$line" | sed -nE 's/^[^ ]+ \(([^)]*)\).*/\1/p')"; NEW="${line##* }"
    [ -n "$PKG" ] && add "$PKG" "$PKG" "$CUR" "$NEW" "recommended" "brew"
  done < /tmp/.lannoc-brew-outdated
  rm -f /tmp/.lannoc-brew-outdated
fi
N="$(printf '%s' "$ITEMS" | grep -o '"id":' | wc -l | tr -d ' ')"
if [ -n "$SERVER" ] && [ -n "$TOKEN" ]; then
  printf '{"action":"report_updates","updates":[%s]}' "$ITEMS" | curl -fsS -m 20 $CURLPIN -X POST -H "Content-Type: application/json" -H "Authorization: Bearer $TOKEN" --data-binary @- "$SERVER/api/v56/rmm-agent/script-callback" >/dev/null || echo "Could not report updates to LAN NOC"
fi
echo "Found $N available update(s)."
