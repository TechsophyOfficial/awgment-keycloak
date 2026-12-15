# Enterprise IdP configuration (UC-FED-01..04)

Every tenant realm ships the `first-broker-login-no-email-link` flow (`idp-create-user-if-unique` only; no
auto-link, confirm-link, existing-user detection or email-verification linking) and binds it as the realm's
first broker login flow. IdPs are **not** committed per tenant; they are created per realm from the templates in
`realm-templates/idp/` (or by `awgment-app-account` via the admin API).

## Add an IdP

```bash
# Microsoft Entra ID: one IdP per Entra tenant (never /common, /organizations, /consumers)
python3 scripts/render_idp.py entra  entra-corp-a  <ENTRA_TENANT_GUID_A> "Corp A" > corp-a.json
python3 scripts/render_idp.py entra  entra-corp-b  <ENTRA_TENANT_GUID_B> "Corp B" > corp-b.json
# Google Workspace, pinned to one hosted domain
python3 scripts/render_idp.py google google-corp   corp.example.com      "Corp Google" > google.json
```

Each file holds `identityProviders` + `identityProviderMappers`. Client id/secret are `${ALIAS_CLIENT_ID}` /
`${ALIAS_CLIENT_SECRET}` placeholders (alias upper-cased, `-` becomes `_`); supply them from a secret store.
The renderer refuses non-GUID Entra tenants and wildcard Google domains.

## Safety properties (checked by `scripts/verify_realm.py`)

- Allowlisted providers only: `oidc`, `keycloak-oidc`, `microsoft`, `google`, `saml`.
- Single-tenant issuer/endpoints; `validateSignature=true`, `useJwksUrl=true`, `syncMode=FORCE`.
- `oidc-user-session-note-idp-mapper` (`syncMode=FORCE`) copies the pinned tenant claim into a session note
  **only when it equals the configured tenant**: Entra `tid` -> note `tid`, Google `hd` -> note `hd`. `awgment-web`
  maps both notes to `idp_tenant_id`; `identity_provider` comes from Keycloak's own session note. A token for any
  other tenant stamps nothing, so `idp_tenant_id` is absent and `awgment-app-account` fails closed.
- Request parameters (`?idp_tenant_id=...`) and user attributes cannot set these claims.

## Multiple Entra tenants in one realm

Register one IdP per Entra tenant (`entra-corp-a`, `entra-corp-b`). Use this only for subsidiaries that share one
Awgment tenant schema; separate customers MUST use separate realms. On the Entra side set the Enterprise
Application to *Assignment required = Yes* so B2B guests cannot sign in. Register each `(idp_alias, tid)` in
`tp_trusted_idp` and `(domain_name, idp_alias)` in `tp_domain_allowlist` in `awgment-app-account`.

## Routing

- IdP buttons render on the login page (theme work in a later PR).
- `kc_idp_hint=<idp_alias>` on the authorization request skips the chooser (tested).
- Email-domain Home Realm Discovery is **not implemented** here; it needs a custom authenticator or an app-side
  router that sets `kc_idp_hint`.

## Decision: keep `trustEmail=true`

Decided: the IdP templates keep `trustEmail=true`. These IdPs are single-tenant enterprise directories (Entra pinned to one
`tid`, Google pinned to one `hostedDomain`), so a new SSO user's email comes from the organisation the tenant already approved.
Without it every new SSO user would be pushed through `VERIFY_EMAIL` (realm `verifyEmail=true`) before getting a token, which
adds a pointless step and fails for IdPs that cannot receive the mail. It does not open account takeover: automatic account
linking is disabled (`first-broker-login-no-email-link`), so a trusted email can never attach an SSO login to an existing user.
Residual risk: an email is only as trustworthy as the tenant that issues it, so `awgment-app-account` must keep gating on
`awgment_status` and `tp_trusted_idp`, never on email alone.

## Apple sign-in

Not supported by design. The old Apple provider jar was removed and no template defines an `apple` provider; the contract
verifier only allows `oidc`, `keycloak-oidc`, `microsoft`, `google` and `saml`.

## Local MFA

TOTP (`CONFIGURE_TOTP`) and WebAuthn (`webauthn-register`, `webauthn-register-passwordless`) required actions are
enabled; assign them per user or via a policy. The Twilio/AWS SNS SMS OTP SPI is retired.

## Local dev

`scripts/render-realms.sh` imports the `acme` tenant with two IdPs, `mock-entra` (tid `1111...`) and
`mock-entra-b` (tid `2222...`, same user email, to exercise collisions). `scripts/it_federation.py` runs the live checks.
