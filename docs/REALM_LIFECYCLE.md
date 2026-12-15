# Tenant realm suspension and reactivation (UC-REALM-04)

Behaviour verified live by `scripts/it_realm_lifecycle.py` (runs in CI via `scripts/ci_smoke.sh`).

## Suspend
`awgment-admin-sync` (per-realm, holds `manage-realm`) sends `PUT /admin/realms/{tenantId}` with `{"realm": "<tenantId>", "enabled": false}`.
Immediately, in that realm:
- the login page / authorization endpoint stops serving the login form,
- `client_credentials` is refused,
- `refresh_token` exchanges are refused,
- no **new** `awgment-admin-sync` token can be issued.

Access tokens already issued stay valid until they expire. That window is bounded by `accessTokenLifespan <= 300s`
(contract rule), so a suspended tenant's sibling services see at most 5 minutes of stale access.

## Reactivate: needs credentials that live OUTSIDE the tenant realm
Because a disabled realm cannot issue tokens, the per-realm `awgment-admin-sync` client **cannot re-enable its own realm**
(a token obtained before suspension only works until it expires). `awgment-app-account` must reactivate with a
`master`-realm (or platform-level) admin credential, then:

1. `PUT /admin/realms/{tenantId}` `{"enabled": true}`
2. Re-run the contract verifier (`UC-REALM-03`) against the live realm.
3. If it fails, keep the tenant `SUSPENDED` in PostgreSQL and set `enabled=false` again.

The Keycloak-side check used here is `scripts/verify_realm.py --live` on a `partial-export?exportClients=true&exportGroupsAndRoles=true`
of the running realm (built-in clients/roles are ignored). The authoritative gate is `KeycloakRealmContractVerifier` in `awgment-app-account`.
The live test proves drift (brute-force off, duplicate emails allowed) is detectable after a re-enable.
