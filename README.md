# awgment-keycloak

Keycloak identity provider for the Awgment platform: **Keycloak 26.8.3 (Quarkus)**, PostgreSQL 16, multi-tenant realms,
single-tenant enterprise IdP federation, an admin-locked user profile, and CSP-safe `awgment` themes with per-tenant branding.

The contract this repo implements is [USE_CASES.md](USE_CASES.md) (23 use cases, 6 domains). The previous WildFly / Keycloak 11
implementation is archived at tag `legacy-v1-baseline`; nothing from it is carried over (no EAR/SPI jars, no embedded keys, no v1 realm import).

> **Security:** the image is built on Keycloak 26.8.3, the latest patch of the only supported minor release ([docs/KEYCLOAK_VERSION.md](docs/KEYCLOAK_VERSION.md)). Trivy reports no fixable CRITICAL or HIGH findings ([docs/SECURITY_SCAN.md](docs/SECURITY_SCAN.md)).

## Repository layout

| Path | What it is |
| --- | --- |
| `Dockerfile` | Multi-stage build on `quay.io/keycloak/keycloak:26.8.3`: builds + tests the branding provider (Maven), runs `kc.sh build`, ships a non-root (UID 1000) `start --optimized` image. |
| `docker-compose.yml`, `.env.example` | Local dev stack: Keycloak (`start-dev`), PostgreSQL 16, Mailpit. |
| `realm-templates/` | Source of truth for realms: `platform`, `tenant` (`__TENANT_ID__`), `mock-entra` (dev only) and `idp/` fragments. Placeholders only, no secrets. |
| `realms/` | Rendered dev realms imported by compose (`scripts/render-realms.sh`). |
| `themes/awgment/` | `login` (keycloak.v2 / PatternFly 5) and `email` themes, en/fr/ja. No inline handlers, no external hosts. |
| `providers/branding/` | The only custom Java: login-forms provider that validates `awgment.brand.*` realm attributes. |
| `k8s/` | Hardened Kubernetes manifests (Kustomize). |
| `scripts/` | Renderers, contract verifier, live test suites, CI gates, the release-gate runner. |
| `docs/` | Topic guides (below). |

## Quick start (local)

```bash
cp .env.example .env                  # dev-only placeholder values; change the ports if they clash
scripts/build-providers.sh            # builds providers/branding/target/*.jar in a Maven container (needs only Docker)
scripts/render-realms.sh              # realm-templates/ -> realms/
docker compose up -d
```

Keycloak `http://localhost:${KEYCLOAK_HTTP_PORT}` (health and metrics on `:${KEYCLOAK_MGMT_PORT}`), Mailpit UI `:${MAILPIT_UI_PORT}`.
Imported realms: `platform`, `acme` (a sample tenant with two mock Entra IdPs), `mock-entra`, `mock-entra-b`. Stop with `docker compose down -v`.

### Configuration

All runtime configuration is `KC_*` environment variables; nothing environment-specific is baked into the image.

| Variable | Purpose |
| --- | --- |
| `POSTGRES_*`, `KC_BOOTSTRAP_ADMIN_*` | Database and bootstrap admin credentials (dev placeholders in `.env.example`). |
| `AWGMENT_SERVICE_CLIENT_SECRET`, `AWGMENT_ADMIN_SYNC_SECRET` | Secrets of the two confidential clients, substituted into realm imports. |
| `AWGMENT_WEB_REDIRECT_URI`, `AWGMENT_WEB_ORIGIN` | Where `awgment-web` may redirect after login / its CORS origin. No wildcards allowed in production. |
| `PPM_WEB_REDIRECT_URI`, `PPM_WEB_POST_LOGOUT_REDIRECT_URI`, `PPM_WEB_ORIGIN`, `PPM_ADMIN_SYNC_SECRET` | techsophy PPM clients in every tenant realm: `ppm-web` (SPA, PKCE, `aud=ppm-api`) and `ppm-admin-sync` (manage/view/query users only). See [docs/PPM_INTEGRATION.md](docs/PPM_INTEGRATION.md). |
| `AWGMENT_BRAND_ALLOWED_ORIGINS` | https origins tenant branding assets may load from (also placed in realm CSP `img-src`). |
| `MOCK_ENTRA_*` | Dev-only mock IdP. |
| `KC_HOSTNAME`, `KC_PROXY_HEADERS` | Public URL and proxy mode (see [docs/KUBERNETES.md](docs/KUBERNETES.md)). |

## Testing

```bash
python3 scripts/test_verify_realm.py        # contract verifier incl. mutation (fail-closed) tests
python3 scripts/test_checks.py              # k8s / repo hygiene gates must fail on bad input
python3 scripts/check_repo_hygiene.py       # no legacy artifacts, keys, literal secrets, CDN URLs
python3 scripts/check_theme_hygiene.py
python3 scripts/check_k8s.py                # needs PyYAML
scripts/ci_smoke.sh <image>                 # full run: the built image, hardened like k8s, + PostgreSQL 16 + Mailpit
```

`scripts/ci_smoke.sh` ends with **`scripts/acceptance.py`**, the Phase 7 release gate for the 8 scenarios in USE_CASES.md Section 8:

| # | Scenario | Evidence |
| --- | --- | --- |
| 1 | Non-root container, probe isolation, no legacy artifacts | `acceptance.py` image checks + `check_repo_hygiene.py` |
| 2 | Realm contract, positive and fail-closed | `test_verify_realm.py`, live `verify_realm.py --live` in `it_realm_lifecycle.py` |
| 3 | User profile tamper resistance | `it_users.py` |
| 4 | Single-tenant IdP, no email auto-linking, native TOTP MFA | `it_federation.py`, `it_mfa.py` |
| 5 | Token scoping, `azp` / `client_id` anti-spoofing | `it_users.py` |
| 6 | Synchronous revocation, realm suspension | `it_users.py`, `it_realm_lifecycle.py` |
| 7 | Localized action emails (en/fr/ja) | `it_themes.py` (Mailpit) |
| 8 | CSP, per-tenant branding safety, zero secrets/wildcards | `it_themes.py`, `it_branding.py`, hygiene + verifier |

**Scope limit:** these suites check the Keycloak side only. The consumers in `awgment-app-account` (`KeycloakRealmContractVerifier`,
`ServiceAccountPrincipalDetector`, `JwtAuthorizedPartyValidator`) and its Phase 7 end-to-end suite are not run from this repo.

## Guides

- [docs/IDP_CONFIGURATION.md](docs/IDP_CONFIGURATION.md): Entra / Google / mock IdP templates, multi-Entra, MFA, `trustEmail` decision.
- [docs/TENANT_BRANDING.md](docs/TENANT_BRANDING.md): `awgment.brand.*` attributes and validation rules.
- [docs/REALM_LIFECYCLE.md](docs/REALM_LIFECYCLE.md): suspension / reactivation, and why reactivation needs master credentials.
- [docs/TOKEN_EXCHANGE.md](docs/TOKEN_EXCHANGE.md): RFC 8693 readiness (disabled by default).
- [docs/KUBERNETES.md](docs/KUBERNETES.md): deployment, probes, secrets, hardening.
- [docs/SECURITY_SCAN.md](docs/SECURITY_SCAN.md): vulnerability baseline.
- [docs/KEYCLOAK_VERSION.md](docs/KEYCLOAK_VERSION.md): why Keycloak 26.8.3, what changes and what to test.

## CI

`.github/workflows/ci.yml` (GitHub Actions) runs the static gates, builds the image, reports a Trivy scan and runs `scripts/ci_smoke.sh`
on PRs to `main` and `modernize/v2-keycloak-26`. `.circleci/config.yml` is kept for the `dev` branch; no image is published by either yet (registry decision pending).

## Migrating from the v1 deployment

There is **no data migration** from Keycloak 11. Realms are re-created from the templates; users are staged by
`awgment-app-account` (JIT onboarding). Retired: custom SMS-OTP SPI (replaced by native TOTP/WebAuthn), the Apple social provider,
`ts_awgment_user_register_spi.jar`, customer themes (`mafkeycloak`, `emp360`, `playground`, `ticketing`). The RSA-4096 key that was embedded in the old
registration SPI is still in git history; rotate it if anything still trusts it.
