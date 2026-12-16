# Keycloak version decision

**Decision: move from Keycloak 26.0.5 to Keycloak 26.8.3** (the newest patch of the newest minor release).
Status: **done**. The repository builds on 26.8.3; the results of the upgrade are recorded below.

## Why 26.8.3

Keycloak's release policy ([RELEASES.md](https://github.com/keycloak/keycloak/blob/main/RELEASES.md)) is:

- "The latest minor release receives patch releases for critical bugs and security vulnerabilities."
- When a new minor is published, the previous minor is no longer supported, so users must move to each new minor to stay supported.
- Security fixes ship as patch releases of the latest minor only.

So the only supported line is the newest minor, and a "patched version" means the latest patch of it. Today that is
**26.8.x, latest patch 26.8.3** (listed in the 26.8.3 release notes and published on `quay.io/keycloak/keycloak`).

| Option | Verdict |
| --- | --- |
| 26.0.5 (previous) | Unsupported; affected by CVE-2026-18963 and many HIGH findings (see `SECURITY_SCAN.md`). |
| 26.7.2 to 26.7.5 | Contains the CVE-2026-18963 fix, but 26.7 is no longer a supported minor now that 26.8 exists, so it receives no further patches. |
| 26.4.15 / 26.6.6 (backports) | Older lines, also no longer supported minors. |
| **26.8.3** | Supported line. Keycloak states 26.8 is supported until **2027-09-30** (six months after the planned 27.0 release in March 2027). |

CVE-2026-18963 (reset-credentials flow bypass, unauthenticated account takeover) is reported as affecting 26.0.0 to 26.7.1 and fixed from 26.7.2
([upstream issue](https://github.com/keycloak/keycloak/issues/51833)). 26.8.3 is a later release on top of that fix. The upgrade PR must
confirm this with a Trivy scan of the built 26.8.3 image rather than assume it.

## Planning note: Keycloak 27

27.0 is planned for March 2027 ([announcement](https://www.keycloak.org/2026/12/keycloak-27-breaking-changes)). Items that affect this repo:

- `start --optimized` is removed in 27 (our Dockerfile and Compose use it); plan the change before moving to 27.
- Token Exchange V1 and Fine-Grained Admin Permissions V1 are removed (we use neither).
- Server requires OpenJDK 21 or newer (the image already uses 21).
- PatternFly 6 will break custom themes; re-test `themes/awgment` then.
- The "unmanaged attributes" setting and deprecated Admin API fields are removed.

Staying on 26.8.x gives support until 2027-09-30, so the move to 27 does not have to happen at release.

## What changed in this repo

| Area | Change |
| --- | --- |
| `Dockerfile` (2 `FROM` lines), `docker-compose.yml`, `providers/branding/pom.xml`, `k8s/deployment.yaml` tag | `26.0.5` to `26.8.3`; the branding provider compiles against the new SPI and its unit tests pass in the image build. |
| `realm-templates/tenant-realm.json` | `awgment-admin-sync` now has the `kc-admin-api` default client scope (required by the Admin REST API since 26.8.2). Its token audience becomes that realm's admin URL, so the client still cannot administer other realms. |
| `themes/awgment/login/*.ftl`, `theme.properties`, `awgment.js` | Every overridden page is rebased on the 26.8.3 upstream template with only the inline-handler changes applied (the old copies were forks of 26.0.5 and broke the session-polling script). Four pages were added (update password, recovery-code input, passkey conditional login, WebAuthn error). `darkMode=false`: the brand palette is light-only. |
| `scripts/it_token_exchange.py` (new), `scripts/acceptance.py` | Live standard token exchange test, added to release-gate scenario 5. |
| `USE_CASES.md`, `README.md`, `docs/*` | Version text, scan baseline and token exchange notes updated. |

## Upgrade risks and outcomes (from the Keycloak upgrading guide)

These are the documented changes between 26.0.x and 26.8.3 most likely to touch this repo, with what the upgrade found.

**Outcome summary:** items 1 and 7 needed changes in this repo, and the upgrade also surfaced three import and token changes that
affect any realm file not generated from our templates (see "Found during the upgrade" below). For the remaining items no
failure showed up in the release gate or in the `awgment-app-account` suites; items 11 and 12 apply to a real deployment, not to
the empty test database.

1. **Admin REST API audience (26.8.2).** Admin API calls need the `kc-admin-api` scope and audience; custom clients must be given it or get 401.
   **Confirmed:** the sync client got HTTP 401 until `kc-admin-api` was added to its default scopes (done in the tenant template).
2. **Realm import validation (26.8.2 / 26.8.3).** Protocol mappers are validated at import; session-note mappers that read IdP tokens or
   `keycloak.userModel` are rejected, and protocol-mapper management needs `manage-realm`. Our mappers must import cleanly.
3. **Redirect URI rules (26.6.3 / 26.7.3).** Wildcards no longer apply to the hostname; `state`, `code` and `session_state` in redirect URIs are rejected by default.
4. **Token and introspection changes (26.6.2, 26.8.x).** Introspection returns inactive when the client is not in `aud`; UserInfo rejects lightweight tokens;
   `act.sub` is the user ID; disabled clients are not added to `aud`. Check the token contract tests.
5. **Auto-linking and email trust (26.8.2).** Auto-linking needs a trusted email, and org domain membership needs a verified email. We disable account linking, so
   confirm the first-broker-login flow still behaves the same.
6. **Required actions (26.6.2, 26.7.0).** Required actions are one-time by default, and Configure OTP and Update Password moved after Verify Email at self-registration.
7. **Login theme (26.4 to 26.8).** Message keys no longer support HTML (26.5.0); base themes are abstract (26.6.0); FreeMarker 2.3.32 defaults and
   login button layout changed (26.7.0); `social-providers.ftl` was redesigned (26.8.0). **Confirmed:** our forked `template.ftl` threw a
   JavaScript error because the session-polling script changed; all overridden pages were rebased on the 26.8.3 upstream.
8. **Login-forms SPI.** Several SPI classes changed (26.3 to 26.8); the `AwgmentLoginFormsProvider` subclass must still compile and its tests pass.
9. **Health, hostname and proxy.** Management ports open during initialisation (use `/health/ready`, 26.6.0); `X-Forwarded-*` headers are honoured only for trusted proxies (26.2.0);
   paths with `..`, `//` or `;` return 400 (26.4.3, 26.5.2).
10. **Defaults.** Shutdown timeout 10 s; session cookies SHA-384 and AES-256 keys (26.7.0); async commit on PostgreSQL (26.7.0). Check the container probes and the smoke test.
11. **Database.** New columns and indexes are created at migration (26.3 to 26.6, including a new `REALM_ID` column on `OFFLINE_CLIENT_SESSION`).
    Large existing databases need downtime and, over 300,000 rows, manual index creation. PostgreSQL 16 stays supported.
12. **Data migration from the old stack.** Not covered by this upgrade; no Keycloak 11 data is carried over.

## Found during the upgrade

1. **Admin API needs `kc-admin-api` (26.8.2).** Fixed in the tenant template (see above).
2. **Theme templates are forks.** A copy of an upstream template silently goes stale; the 26.0.5 copy of `template.ftl` broke login-page scripts on
   26.8.3. After every Keycloak bump, diff `themes/awgment/login/*.ftl` against the upstream theme in the new image and re-apply only our changes.
3. **Realm import is stricter (26.8.x).** The import directory requires the file name to match the realm (`acme-realm.json` for realm `acme`),
   and the SMTP `from` must be a valid email address. Realm files written by hand or copied from older exports can fail to import.
4. **`client_id` on service-account tokens comes from the `service_account` client scope (26.1.0).** A client imported without that scope
   gets tokens with no `client_id` claim. Our templates assign the scope explicitly; any other realm JSON must do the same.
5. **Defaults that changed:** "Sign out from other devices" on the update-password page is unchecked by default (26.3.0) and the login card has
   a thin top border from the newer PatternFly styles. Both are cosmetic.

## Verification performed

- `scripts/ci_smoke.sh` on the built image: all 8 release-gate scenarios pass.
- All `it_*` suites and `test_verify_realm.py` pass.
- Trivy scan of the new image recorded in `docs/SECURITY_SCAN.md`: 0 fixable CRITICAL and 0 fixable HIGH findings (previously 9 and 107).
- `awgment-app-account`: the 40 integration tests and the `keycloakCompatTest` run on the new image.
- Login, forgot-password, OTP and email pages checked in a browser in en, fr and ja.

## Sources

- [Keycloak RELEASES.md (support and patch policy)](https://github.com/keycloak/keycloak/blob/main/RELEASES.md)
- [Keycloak 27 breaking changes and 26.8 support date](https://www.keycloak.org/2026/12/keycloak-27-breaking-changes)
- [Keycloak upgrading guide](https://www.keycloak.org/docs/latest/upgrading/index.html)
- [Keycloak release notes](https://www.keycloak.org/docs/latest/release_notes/index.html)
- [CVE-2026-18963 upstream issue](https://github.com/keycloak/keycloak/issues/51833)
