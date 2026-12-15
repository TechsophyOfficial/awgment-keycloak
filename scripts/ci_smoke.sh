#!/usr/bin/env bash
# UC-KCIMG-04: ephemeral PostgreSQL 16 + Keycloak (the built image, run with the SAME hardening as k8s/deployment.yaml:
# non-root, read-only root fs, all capabilities dropped, no-new-privileges) importing the sanitized dev realms.
# Verifies /health/{started,ready,live} on :9000, the live realm contract, and the live integration suites.
# Usage: scripts/ci_smoke.sh <image>      (needs docker + python3; nothing is published)
set -euo pipefail
IMAGE="${1:?usage: ci_smoke.sh <image>}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
N="awgsmoke-$$"; HTTP="${SMOKE_HTTP_PORT:-28080}"; MGMT="${SMOKE_MGMT_PORT:-29000}"; MAIL="${SMOKE_MAIL_PORT:-28025}"
rnd() { head -c 24 /dev/urandom | base64 | tr -dc 'A-Za-z0-9' | head -c 24; }
PG_PW="$(rnd)"; export KC_BOOTSTRAP_ADMIN_PASSWORD="$(rnd)"
export AWGMENT_SERVICE_CLIENT_SECRET="$(rnd)" AWGMENT_ADMIN_SYNC_SECRET="$(rnd)" MOCK_ENTRA_CLIENT_SECRET="$(rnd)" MOCK_ENTRA_USER_PASSWORD="$(rnd)"
export AWGMENT_BRAND_ALLOWED_ORIGINS="https://cdn.brand.test"
BASE="http://localhost:$HTTP"
cleanup() { rc=$?; [ $rc -ne 0 ] && docker logs "$N-kc" 2>&1 | tail -40 || true
            docker rm -f "$N-kc" "$N-pg" "$N-mail" >/dev/null 2>&1 || true; docker network rm "$N" >/dev/null 2>&1 || true; exit $rc; }
trap cleanup EXIT

docker network create "$N" >/dev/null
docker run -d --name "$N-pg" --network "$N" -e POSTGRES_DB=keycloak -e POSTGRES_USER=keycloak -e POSTGRES_PASSWORD="$PG_PW" postgres:16 >/dev/null
docker run -d --name "$N-mail" --network "$N" -p "$MAIL:8025" axllent/mailpit >/dev/null
for i in $(seq 1 30); do docker exec "$N-pg" pg_isready -U keycloak -d keycloak >/dev/null 2>&1 && break; sleep 2; done

docker run -d --name "$N-kc" --network "$N" -p "$HTTP:8080" -p "$MGMT:9000" \
  --user 1000:0 --read-only --cap-drop ALL --security-opt no-new-privileges \
  --tmpfs /tmp:rw,size=256m --tmpfs /opt/keycloak/data:rw,size=512m,uid=1000,gid=0 \
  -v "$ROOT/realms":/opt/keycloak/data/import:ro \
  -e KC_DB=postgres -e KC_DB_URL_HOST="$N-pg" -e KC_DB_URL_DATABASE=keycloak -e KC_DB_USERNAME=keycloak -e KC_DB_PASSWORD="$PG_PW" \
  -e KC_BOOTSTRAP_ADMIN_USERNAME=admin -e KC_BOOTSTRAP_ADMIN_PASSWORD \
  -e KC_HTTP_ENABLED=true -e KC_HOSTNAME_STRICT=false -e KC_PROXY_HEADERS=xforwarded -e KC_HOSTNAME="$BASE" \
  -e KC_DEV_BASE_URL="$BASE" -e MOCK_ENTRA_BROKER_REDIRECT_URI="$BASE/realms/acme/broker/mock-entra/endpoint" \
  -e MOCK_ENTRA_B_BROKER_REDIRECT_URI="$BASE/realms/acme/broker/mock-entra-b/endpoint" \
  -e AWGMENT_SERVICE_CLIENT_SECRET -e AWGMENT_ADMIN_SYNC_SECRET -e MOCK_ENTRA_CLIENT_SECRET -e MOCK_ENTRA_USER_PASSWORD -e AWGMENT_BRAND_ALLOWED_ORIGINS \
  -e KC_SMTP_HOST="$N-mail" -e KC_SMTP_PORT=1025 \
  "$IMAGE" start --optimized --import-realm >/dev/null

ok() { echo "PASS $1"; }
for i in $(seq 1 90); do curl -sf "http://localhost:$MGMT/health/ready" >/dev/null && break; sleep 2; done
for p in started ready live; do
  [ "$(curl -s -o /dev/null -w '%{http_code}' "http://localhost:$MGMT/health/$p")" = 200 ] || { echo "FAIL /health/$p"; exit 1; }; ok "/health/$p is 200 on :9000"
done
[ "$(curl -s -o /dev/null -w '%{http_code}' "$BASE/health/ready")" != 200 ] && ok "health is NOT served on the public :8080 port" || { echo "FAIL health exposed on 8080"; exit 1; }
[ "$(curl -s "http://localhost:$MGMT/metrics" | grep -c '^jvm_')" -gt 0 ] && ok "/metrics served on :9000"
[ "$(docker exec "$N-kc" id -u)" = 1000 ] && ok "runs as uid 1000"

export KC_BASE="$BASE" MAILPIT_BASE="http://localhost:$MAIL"
python3 "$ROOT/scripts/it_realm_lifecycle.py"
python3 "$ROOT/scripts/it_federation.py"
python3 "$ROOT/scripts/it_themes.py"
python3 "$ROOT/scripts/it_branding.py"
echo "SMOKE OK"
