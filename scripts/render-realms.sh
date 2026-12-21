#!/usr/bin/env bash
# Renders local-dev realm import files from realm-templates/ into realms/.
#   scripts/render-realms.sh            -> platform, mock-entra, mock-entra-b, acme, techsophy + globex (PPM demo companies)
#   scripts/render-realms.sh acme beta  -> same, with the named tenants
# Files contain ${ENV} placeholders only; Keycloak substitutes them at import time.
set -euo pipefail
cd "$(dirname "$0")/.."
exec python3 scripts/render_realms.py "$@"
