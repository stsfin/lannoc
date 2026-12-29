#!/usr/bin/env bash
# Tries both charts on a small throwaway cluster (kind). GitHub's build runs it.
#   test-charts.sh DIST VERSION
set -euo pipefail
dist="$1"; v="$2"; released=5.42.0  # the last version with only one chart
trap 'echo "::error::line $LINENO: $BASH_COMMAND"' ERR
ok() { echo "ok: $1"; }
work="$(mktemp -d)"
curl -fsSL -o "$work/old.tgz" "https://github.com/stsfin/lannoc/releases/download/v$released/lannoc-$released.tgz"

names() { helm template demo "$1" --set ingress.enabled=true | grep -E 'demo-|kubernetes.io/name:'; }
names "$work/old.tgz" > "$work/old"; names "$dist/lannoc-$v.tgz" > "$work/lannoc"; names "$dist/z9-$v.tgz" > "$work/z9"
diff "$work/old" "$work/lannoc"; ok "the lannoc chart has the same names as in $released"
diff <(sed 's/lannoc/z9/g' "$work/lannoc") "$work/z9"; ok "the z9 chart has the new ones"

kind create cluster --name z9test --wait 120s
helm install demo "$work/old.tgz"
helm upgrade demo "$dist/lannoc-$v.tgz"; ok "an installation of $released is updated"
uid="$(kubectl get pvc demo-lannoc-data -o jsonpath='{.metadata.uid}')"
refused() { ! helm upgrade "$1" "$2" > "$work/out" 2>&1 && cat "$work/out" && grep -q "Update it with the file $3-" "$work/out"; }
refused demo "$dist/z9-$v.tgz" lannoc; ok "the z9 chart refuses it"
[ "$(kubectl get pvc demo-lannoc-data -o jsonpath='{.metadata.uid}')" = "$uid" ]; ok "its data is still there"
helm install new "$dist/z9-$v.tgz"
kubectl get deployment/new-z9 service/new-z9 pvc/new-z9-data; ok "a new installation has the new names"
helm upgrade new "$dist/z9-$v.tgz"; ok "and is updated"
refused new "$dist/lannoc-$v.tgz" z9; ok "the lannoc chart refuses it"
kind delete cluster --name z9test
