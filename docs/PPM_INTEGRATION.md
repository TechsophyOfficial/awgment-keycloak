# techsophy PPM on the unified awgment Keycloak

PPM signs in through this Keycloak like every other application: **one realm per company**, invite-only, and two
sign-in methods on the same page: username/password and **Office365 Login** (the company's Entra ID).

## What every tenant realm carries for PPM

| Client | Kind | Purpose |
| --- | --- | --- |
| `ppm-web` | public, standard flow + PKCE S256, no direct grants, `fullScopeAllowed=false` | PPM single-page app. Access tokens carry `aud=ppm-api` and, for brokered sign-ins, `identity_provider` (e.g. `office365`). |
| `ppm-admin-sync` | confidential service account, `kc-admin-api` scope | PPM invites password users into the realm. Holds only `realm-management` `manage-users`, `view-users`, `query-users`, so a token manages users of its own realm only. |

`scripts/verify_realm.py` enforces both shapes when the clients are present (mutation tests in `test_verify_realm.py`).
Settings: `PPM_WEB_REDIRECT_URI`, `PPM_WEB_POST_LOGOUT_REDIRECT_URI`, `PPM_WEB_ORIGIN`, `PPM_ADMIN_SYNC_SECRET`.

## Office 365

Each company realm gets one Entra IdP with the alias **`office365`** (PPM's button sends `kc_idp_hint=office365`):

```bash
python3 scripts/render_idp.py entra office365 <COMPANY_ENTRA_TENANT_GUID> "Office365 Login" > office365.json
```

Entra side: single-tenant app registration, redirect URI `https://<keycloak>/realms/<realm>/broker/office365/endpoint`,
Enterprise Application *Assignment required = Yes*.

One method per person, no account linking (`first-broker-login-no-email-link` stays): PPM records each invited user as
PASSWORD or OFFICE365 and refuses the other method. An Office 365 user's Keycloak account is created at their first
brokered sign-in; PPM matches it to the invitation by the IdP-verified email and then pins the token subject.

## Company staff must use Office 365

Realm attributes (validated by the branding provider, `BrandValidator`):

| Attribute | Value | Effect |
| --- | --- | --- |
| `awgment.sso.domains` | space/comma list of plain domains, max 20 (e.g. `techsophy.com techsophy.in`) | On the login page, an email on these domains typed into the password form does not submit: a localized nudge (en/fr/ja) and a **Continue with Office 365** button appear instead. |
| `awgment.sso.idpAlias` | IdP alias, default `office365` | The identity provider the nudge sends to. |

An invalid entry disables the nudge (the whole list is dropped). It is a login-page convenience: the applications
enforce the rule (PPM refuses password sign-ins and password invitations for these domains). Keep the list equal to
the PPM tenant's *Office 365 domains*.

## Login page (shared by every application)

The `awgment` login theme is the same for every application of a company, so it carries nothing product-specific:

* a plain page with the company mark (`awgment.brand.title` and logo) above one centred card;
* the card names the application that asked for the sign-in, from its Keycloak client name
  ("Sign in to continue to PPM"), so a new application needs no theme change, only a short client `name`;
* when `awgment.sso.idpAlias` is set, **Continue with Office 365** is the first button; the email form below it is
  for invited externals, and other identity providers (if any) are listed after the form;
* the language switch appears only when the realm supports more than one locale. Realms rendered as
  `name:office365` are English-only (`supportedLocales: ["en"]`); `acme` keeps en/fr/ja for the localization tests.

System fonts only, no external assets, no inline handlers (CSP-safe); the card fades in once and nothing else moves.

## Local demo

`scripts/render-realms.sh` (no arguments) renders `acme` plus the PPM demo companies `techsophy` and `globex`, each
with a mock Office 365 (`office365` → realm `mock-entra`, user `alice@mock-entra.local`, password
`MOCK_ENTRA_USER_PASSWORD`). The `name:office365` argument form renders such a company realm.
Then follow the PPM repository's `docs/operations/awgment-keycloak.md`.

For other machines on the LAN, `docker-compose.lan.yml` serves Keycloak over HTTPS (`KC_PUBLIC_URL`, certificate in
the git-ignored `certs/`); it is enabled from `.env` (see `.env.example`). Not for production.
