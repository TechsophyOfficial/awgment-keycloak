#!/usr/bin/env bash
# Renders the local-dev realm import files from realm-templates/ into realms/.
#   scripts/render-realms.sh            -> platform, acme, mock-entra
#   scripts/render-realms.sh acme beta  -> platform, mock-entra + the named tenants
# Files contain ${ENV} placeholders only; Keycloak substitutes them at import time.
set -euo pipefail
cd "$(dirname "$0")/.."
tenants=("$@"); [ ${#tenants[@]} -eq 0 ] && tenants=(acme)
mkdir -p realms
cp realm-templates/platform-realm.json realms/platform-realm.json
cp realm-templates/mock-entra-realm.json realms/mock-entra-realm.json
for t in "${tenants[@]}"; do
  [[ "$t" =~ ^[a-z][a-z0-9_]{1,49}$ ]] || { echo "invalid tenantId: $t" >&2; exit 1; }
  sed "s/__TENANT_ID__/$t/g" realm-templates/tenant-realm.json > "realms/${t}-realm.json"
done
echo "rendered: platform mock-entra ${tenants[*]}"
