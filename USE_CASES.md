# Use Cases Specification: `awgment-keycloak` (`v2.0` — Keycloak 26 Implementation Contract)

**Service:** `awgment-keycloak` (Multi-Tenant Identity Provider & Token Authority)  
**Target Stack:** Keycloak 26.0.5 (Quarkus) · PostgreSQL 16 · Multi-Stage Container Image · Kubernetes / Docker Compose  
**Baseline Tag:** `legacy-v1-baseline` (`09e9319`, Keycloak 11.0.2 WildFly — archived prior to modernization)  
**Related Specifications:**
* [USE_CASES.md](../awgment-app-account/USE_CASES.md) (`v2.3` — `awgment-app-account` Implementation Contract, especially Section 3)
* [GEMINI.md](../GEMINI.md) — Mandatory TDD, complexity, security, and migration rules
* [MIGRATION_GUIDE.md](../MIGRATION_GUIDE.md) — Keycloak 11 → 26 token contract & dependent app coexistence pathway
* [JIT_ONBOARDING_APPROVAL_ARCHITECTURE.md](../JIT_ONBOARDING_APPROVAL_ARCHITECTURE.md) — JIT user staging, trusted IdPs, and fail-closed `awgment_status` enforcement

---

## 1. Explicit Engineering Guarantees, Trust Boundaries & Failure Assumptions

| # | Control Area | Defined Guarantee & Mechanism | Explicit Failure Assumption / Boundary |
| :--- | :--- | :--- | :--- |
| **1** | **Immutable Quarkus 26.0.5 Build & Zero Legacy SPIs** | Multi-stage `Dockerfile` on `quay.io/keycloak/keycloak:26.0.5` executing `/opt/keycloak/bin/kc.sh build --db=postgres --health-enabled=true --metrics-enabled=true --features-disabled=organization`. Runs as non-root `USER 1000`. All WildFly/JBoss configs, legacy EARs, custom SMS OTP JARs, Apple social JAR, and `ts_awgment_user_register_spi.jar` (plus its embedded RSA-4096 keypair) are removed; only a minimal, zero-external-dependency, audited Keycloak 26 Jakarta EE login-forms branding resolver (`UC-THM-04`) is permitted in `/opt/keycloak/providers/` if required. | Startup uses `kc.sh start --optimized`; runtime DB/hostname/proxy flags are injected via `KC_*` environment variables, never baked into the image. |
| **2** | **Platform Control Realm vs. Tenant Realm Isolation** | Separates the **Platform Control Realm** (`platform`, holding Tier 0 `awgment-platform-admin` on `awgment-account`) from **Tenant Realms** (`<tenantId>`). Tenant realms MUST NOT define `awgment-platform-admin` at realm or trusted-client level. `master` is reserved solely for bootstrap/infrastructure operations (`admin-cli` / initial setup). | Assumes `awgment-app-account` enforces `awgment.security.platform-realm` exclusivity on `/accounts/v2/tenants/**` and validates `iss` before JWKS resolution. |
| **3** | **Keycloak 26 Realm Security Contract** | Every tenant realm complies with `KeycloakRealmContractVerifier` before `ACTIVE` admission: zero default Awgment roles/composites/groups, `1 <= accessTokenLifespan <= 300`, `duplicateEmailsAllowed = false`, `verifyEmail = true` when `registrationAllowed = true`, `internationalizationEnabled = true`, non-blank `defaultLocale`, `bruteForceProtected = true`, and `sslRequired = external` (or `all`) in production. | `awgment-app-account` (`UC-TENANT-01`, `UC-TENANT-02`, `UC-TENANT-04`) fails closed (`502`) if any realm setting drifts out of contract. |
| **4** | **Admin-Locked Declarative User Profile** | Uses Keycloak 26 `org.keycloak.userprofile.UserProfileProvider` (`declarative-user-profile`). Locks `awgment_status`, `userId`, `awgment_sync_version`, and `locale` to `permissions.edit = ["admin"]`. Unmanaged attributes are disabled (`unmanagedAttributePolicy` omitted/`null` or `ADMIN_EDIT`) so end users cannot self-assert approval status, Snowflake IDs, or fencing versions via Account Console or User API. | Users edit `locale` through `PUT /accounts/v2/users/me`, which `RECONCILE_USER` syncs into Keycloak as admin. |
| **5** | **Single-Tenant Enterprise IdP Federation & Disabled Auto-Email Linking** | Only allowlisted broker providers (`oidc`, `keycloak-oidc`, `microsoft`, `google`, `saml`) are permitted. Issuers/endpoints MUST be single-tenant (rejecting `/common`, `/organizations`, `/consumers`, and wildcard `hostedDomain`), set `validateSignature = true` (OIDC) and `syncMode = FORCE`, bind a custom `first-broker-login-no-email-link` flow excluding `idp-auto-link`, `idp-confirm-link`, `idp-detect-existing-broker-user`, and `idp-email-verification`, and configure `oidc-user-session-note-idp-mapper` (`syncMode = FORCE`) to populate `idp_tenant_id`. | Prevents cross-tenant Entra/Google login and email-takeover account linking; returning users must also pass `tp_trusted_idp` verification in `awgment-app-account`. |
| **6** | **Scoped Client Topology & Strict Token Claims** | `awgment-account` is `bearerOnly = true`. Interactive login clients (`awgment-web`, `awgment-platform-cli`) define `oidc-audience-mapper` (`aud = awgment-account`), `oidc-usersessionmodel-note-mapper` (`identity_provider`, `idp_tenant_id`), `oidc-usermodel-attribute-mapper` (`awgment_status`, `userId`), and `oidc-group-membership-mapper` (`groups`). Confidential service-account clients (`awgment-service-client`) emit `client_id` + matching `azp` + `aud = awgment-account`. Production clients prohibit wildcard `redirectUris` (`*`) and `webOrigins` (`*`). `JwtAuthorizedPartyValidator` pins accepted `azp` values. | Unrelated clients with `fullScopeAllowed = true` cannot bypass `awgment-app-account` unless explicitly allowlisted in `awgment.security.trusted-human-clients` or `service-account-clients`. |
| **7** | **Bounded Revocation, Synchronous Session Termination & Action Email Localization** | Tenant suspension (`UC-TENANT-04`) sets `realm.enabled = false` to halt all token issuance/refresh platform-wide. User disable/reject executes synchronous `enabled = false` + `awgment_status` update + `logout()` via `awgment-admin-sync`. Local password resets/invites use `execute-actions-email` localized via the user's synced `locale` over TLS SMTP (Mailpit in local dev). Native Keycloak TOTP/WebAuthn replaces retired custom SMS OTP. | Stateless sibling exposure after Keycloak revocation is bounded by `accessTokenLifespan <= 5 minutes` (or `0` with optional Gateway denylist). |
| **8** | **Modernized CSP-Compliant `awgment` Themes & Per-Tenant Branding** | Rebuilds `themes/awgment` (`login` and optional `email`) cleanly on Keycloak 26 (`parent = keycloak.v2` / PatternFly 5). Supports **Option A** config-driven per-tenant login branding via admin-managed realm attributes (`awgment.brand.*`) with strict hex-color validation (`^#[0-9A-Fa-f]{6}$`), HTTPS asset URLs restricted to an allowlisted origin (`AWGMENT_BRAND_ALLOWED_ORIGINS`, aligned with CSP `img-src`), FreeMarker auto-escaping (zero raw HTML/CSS/JS injection), and safe fallback to Awgment defaults. Eliminates external CDN dependencies (Cloudinary, Google Fonts), vendored jQuery/Angular/Flash libraries, inline JS `onclick` handlers, OTP-authenticator buttons, retired modeler marketing copy, and all customer/demo themes (`mafkeycloak`, `emp360`, `playground`, `ticketing`). | Account Console v3 and Admin Console v2 use Keycloak 26 built-in themes without legacy PatternFly 3 / Angular overrides; invalid or disallowed `awgment.brand.*` values are ignored and safely fall back to Awgment defaults. |
| **9** | **Operational Security, Health Probes & Zero-Secret Artifacts** | Exposes `/health/live`, `/health/ready`, `/health/started`, and `/metrics` exclusively on management port `9000`. Enforces `KC_PROXY_HEADERS=xforwarded`, explicit `KC_HOSTNAME`, Kubernetes `Secret` references (never `ConfigMap` secrets), container `securityContext` (`runAsNonRoot`, read-only/minimal privileges), login/admin audit events, and zero hardcoded passwords or secrets in committed files. | Production realm exports/templates must use secret placeholders or post-import provisioning rather than static credentials. |

---

## 2. Actors & Consumers

| Actor / Consumer | Scope | Auth / Interaction Mechanism | Primary Responsibilities |
| :--- | :--- | :--- | :--- |
| **Platform Operator / DevOps** | Container, K8s & CI/CD | Build pipeline, `kc.sh`, `Secret` manifests | Builds immutable Quarkus 26.0.5 image, configures PostgreSQL 16 + SMTP + TLS proxy, validates realm templates and health probes. |
| **Platform Administrator** | `platform` realm | OIDC JWT (`awgment-platform-admin`) | Authenticates against `platform` realm to provision, retry, suspend, and reactivate tenant realms via `awgment-app-account`. |
| **`awgment-app-account` Sync & Contract Engine** | `master` or per-realm `awgment-admin-sync` | Confidential `client_credentials` (`realm-management` least-privilege) | Executes `KeycloakRealmContractVerifier`, toggles `realm.enabled`, reconciles users/groups/roles with `awgment_sync_version` fencing, revokes sessions, and dispatches `execute-actions-email`. |
| **Tenant Human User (`EXTERNAL_IDP` / `KEYCLOAK_LOCAL`)** | `<tenantId>` realm | OIDC Authorization Code (+ PKCE), federated SSO or local password + MFA | Authenticates via `awgment` login theme, satisfies `Verify Email` / MFA if local, completes `POST /accounts/v2/onboarding/session` if unstaged, receives localized action emails. |
| **Backend Service Account** | `<tenantId>` realm | Confidential `client_credentials` (`client_id` + matching `azp`) | Obtains scoped service JWTs for machine-to-machine calls, `Rules.SYSTEM` (`awgment-system-service`), and ACL context/delegated evaluation. |
| **Tenant Application Clients** | `<tenantId>` realm | `awgment-web` (OIDC login), `awgment-app-client` (allowlisted role container) | Initiates user login, requests `awgment-account` audience, refreshes short-lived access tokens (`<= 5 min`), honors `X-Awgment-Token-Refresh-Required`. |
| **API Gateway / Sibling Microservices** | All realms | Stateless JWT signature/JWKS, `iss`, `aud`, `azp`, `awgment_status` checks | Rejects human JWTs where `awgment_status != "ACTIVE"` (sole exception: `POST /accounts/v2/onboarding/session`); honors tenant suspension & short token TTLs. |

---

## 3. Normative Realm, Client, Role & Claim Contract Blueprint

### 3.1 Realm Topology

| Realm | Purpose | Production Settings Baseline | Notes |
| :--- | :--- | :--- | :--- |
| **`platform`** | Platform Control Realm | `enabled=true`, `registrationAllowed=false`, `verifyEmail=true`, `bruteForceProtected=true`, `sslRequired=external`, `accessTokenLifespan <= 300`, `eventsEnabled=true`, `adminEventsEnabled=true` | Hosts `awgment-platform-admin` users only; never admits tenant human onboarding. |
| **`<tenantId>`** | Isolated Tenant Realm (`^[a-z][a-z0-9_]{1,49}$`) | Same baseline + `duplicateEmailsAllowed=false`, `internationalizationEnabled=true`, `defaultLocale="en"`, `loginTheme="awgment"`, `emailTheme="awgment"`, `first-broker-login-no-email-link` | Must pass `KeycloakRealmContractVerifier` prior to `ACTIVE` status in `public.tp_tenant`. |
| **`mock-entra`** *(Local Dev/Test Only)* | Simulated Enterprise IdP | Non-production Docker Compose / Testcontainers simulator | Never deployed to staging or production. |

### 3.2 Declarative User Profile Matrix (`declarative-user-profile`)

| Attribute | View Permissions | Edit Permissions | Validation / Purpose |
| :--- | :--- | :--- | :--- |
| `username` | `["admin", "user"]` | `["admin"]` | Length `3..100`; immutable to end users. |
| `email` | `["admin", "user"]` | `["admin"]` | Valid email, max `255`; admin/IdP-managed. |
| `firstName` | `["admin", "user"]` | `["admin", "user"]` | Max `100`. |
| `lastName` | `["admin", "user"]` | `["admin", "user"]` | Max `100`. |
| `locale` | `["admin", "user"]` | `["admin"]` | Max `20` (BCP-47 tag); synced by `awgment-app-account` from `PUT /users/me` for login & email localization. |
| `awgment_status` | `["admin", "user"]` | **`["admin"]` only** | Mirrors `tp_user.status` (`PENDING_APPROVAL`, `ACTIVE`, `REJECTED`, `DISABLED`). |
| `userId` | `["admin", "user"]` | **`["admin"]` only** | Canonical PostgreSQL Snowflake ID (`BIGINT` serialized as string). |
| `awgment_sync_version` | `["admin"]` | **`["admin"]` only** | Monotonic fencing counter preventing stale outbox overwrites. |

> **Unmanaged Attribute Policy:** Must be omitted/`null` (disabled) or `ADMIN_EDIT` so arbitrary attributes cannot be injected by self-service clients.

### 3.3 Standard Clients & Least-Privilege Admin Scopes

| Client ID | Realm | Type & Grant Flows | Required Protocol Mappers / Scopes | Security Constraints |
| :--- | :--- | :--- | :--- | :--- |
| **`awgment-account`** | `platform`, `<tenantId>` | `bearerOnly: true`, `publicClient: false` | Resource server & authoritative client-role container | Never issues tokens directly; holds Tier 0/1/2/3 `awgment-*` roles. |
| **`awgment-app-client`** | `<tenantId>` | `bearerOnly: true`, `publicClient: false` | Allowlisted business application role container (`awgment.security.manageable-clients`) | Holds Tier 3 application roles created via `UC-KC-02`; non-composite only. |
| **`awgment-web`** | `<tenantId>` | `standardFlowEnabled: true` (Authorization Code + PKCE; confidential or PKCE public) | `aud=awgment-account`, `identity_provider`, `idp_tenant_id`, `awgment_status`, `userId`, `groups` | Explicit HTTPS `redirectUris` & `webOrigins` in production (zero `*`); `directAccessGrantsEnabled=false` in production. |
| **`awgment-platform-cli`** | `platform` | Interactive OIDC / admin CLI client | `aud=awgment-account` | Scoped strictly to `platform` realm `awgment-platform-admin` flows. |
| **`awgment-service-client`** | `<tenantId>` | Confidential `serviceAccountsEnabled: true` (`standardFlowEnabled=false`, `directAccessGrantsEnabled=false`) | `aud=awgment-account`, `client_id` + `azp` emitted by Keycloak client-credentials flow | Verified by `ServiceAccountPrincipalDetector`; holds only scoped roles (`awgment-system-service`, `awgment-acl-evaluate-context`, `awgment-acl-evaluate-delegated`, `awgment-account-read`). |
| **`awgment-admin-sync`** | `<tenantId>` (or `master` admin) | Confidential `serviceAccountsEnabled: true` | `realm-management` roles: `manage-users`, `view-users`, `query-users`, `query-groups`, `manage-realm`, `view-realm`, `view-clients`, `manage-clients`, `view-identity-providers` | Excluded from interactive checks in `KeycloakRealmContractVerifier`; **must NOT** hold `impersonation`, `manage-authorization`, `manage-events`, or `awgment-*` functional roles. |

### 3.4 Required JWT Claims & 4-Tier Role Catalog

* **Required Token Claims (`access_token`):**
  * `iss`: `<keycloak-base-url>/realms/<realm>` (validated as exact prefix before JWKS fetch).
  * `aud`: includes `awgment-account` (via `oidc-audience-mapper`).
  * `azp`: explicitly allowlisted client ID (`JwtAuthorizedPartyValidator`).
  * `client_id`: present and equal to `azp` on `client_credentials` tokens (`ServiceAccountPrincipalDetector`).
  * `identity_provider` & `idp_tenant_id`: mapped from Keycloak user-session notes (present only on brokered logins; `idp_tenant_id` populated from IdP `tid`/`hd`/tenant claim via `oidc-user-session-note-idp-mapper` with `syncMode=FORCE`).
  * `awgment_status` & `userId`: mapped from admin-locked User Profile attributes.
  * `groups`: full group paths via `oidc-group-membership-mapper` (`full.path=true`).
  * `resource_access.awgment-account.roles`: authoritative Awgment functional roles extracted statelessly by `JwtRoleConverter`.
* **4-Tier Role Catalog (`awgment-account` client roles):**
  * **Tier 0 (`platform` realm only):** `awgment-platform-admin`.
  * **Tier 1 (`<tenantId>` realm):** `awgment-account-admin` (approver admin; strictly separated from Tier 2 operators).
  * **Tier 2 (`<tenantId>` realm):** `awgment-account-all`, `awgment-account-create-or-update`, `awgment-account-read`, `awgment-account-delete`, `awgment-acl-create-or-update`, `awgment-acl-read`, `awgment-acl-evaluate-context`, `awgment-acl-evaluate-delegated`, `awgment-system-service`.
  * **Tier 3 (`<tenantId>` realm):** `awgment-user` plus allowlisted `awgment-app-client` business roles.

### 3.5 Per-Tenant Login Branding Attributes (Option A)

Config-driven per-tenant login page customization is driven strictly by admin-managed Keycloak realm attributes (`awgment.brand.*`) without rebuilding container images or maintaining per-customer theme forks:

| Realm Attribute | Validation & Format Rule | CSS / Template Binding | Fallback Behavior |
| :--- | :--- | :--- | :--- |
| `awgment.brand.logoUrl` | Optional `https://` URL matching `AWGMENT_BRAND_ALLOWED_ORIGINS` (or local `${url.resourcesPath}` path); max 512 chars | Rendered in login header `<img>` (CSP `img-src` allows configured origin) | Default Awgment SVG logo |
| `awgment.brand.faviconUrl` | Optional `https://` URL matching `AWGMENT_BRAND_ALLOWED_ORIGINS`; max 512 chars | `<link rel="icon">` | Default Awgment favicon |
| `awgment.brand.backgroundUrl` | Optional `https://` URL matching `AWGMENT_BRAND_ALLOWED_ORIGINS`; max 512 chars | Login layout background image (`img-src` / CSS custom property) | Default local CSS background |
| `awgment.brand.primaryColor` | Strict 6-digit hex `^#[0-9A-Fa-f]{6}$` | Bound to CSS custom property `--awgment-primary-color` | Default Awgment primary color |
| `awgment.brand.accentColor` | Strict 6-digit hex `^#[0-9A-Fa-f]{6}$` | Bound to CSS custom property `--awgment-accent-color` | Default Awgment accent color |
| `awgment.brand.title` | Plain text, max 80 chars, strictly FreeMarker HTML-escaped | Login welcome/card title | `realm.displayName` or `Awgment` |
| `awgment.brand.subtitle` | Plain text, max 160 chars, strictly FreeMarker HTML-escaped | Login welcome/card subtitle | Empty / default subtitle |
| `awgment.brand.footerText` | Plain text, max 160 chars, strictly FreeMarker HTML-escaped | Login page footer text | Default Awgment footer |
| `awgment.brand.supportUrl` | Optional `https://` URL (rejecting `javascript:` / `data:` schemes); max 512 chars | Optional support link (`rel="noopener noreferrer"`) | Omitted |

> **Keycloak 26 Resolver Note:** Because Keycloak 26's default `RealmBean` does not expose arbitrary realm attributes directly to FreeMarker, `UC-THM-04` resolves and validates `awgment.brand.*` via a minimal, zero-dependency Keycloak 26 Jakarta EE `LoginFormsProvider` extension that injects a sanitized, immutable `awgmentBrand` bean into login templates and aligns the CSP `img-src` header with `AWGMENT_BRAND_ALLOWED_ORIGINS`. Any invalid value is rejected and falls back cleanly to the default Awgment value.

---

## 4. High-Level Use Case Map

```mermaid
flowchart LR
    DevOps["Platform Operator - DevOps"]
    PlatformAdmin["Platform Admin"]
    SyncEngine["awgment-app-account Sync Engine"]
    HumanUser["Tenant Human User"]
    SvcClient["Backend Service Account"]
    Gateway["API Gateway and Sibling Apps"]

    subgraph ImageOps["Domain 1: Quarkus Image, Runtime and CI"]
        UC_KCIMG["UC-KCIMG-01..04: Build, Compose, K8s and CI Smoke"]
    end

    subgraph Realms["Domain 2: Multi-Tenant Realms and Contract"]
        UC_REALM["UC-REALM-01..04: Platform, Tenant, Verifier and Suspend"]
    end

    subgraph Federation["Domain 3: Single-Tenant IdPs and MFA"]
        UC_FED["UC-FED-01..04: IdP Setup, Safe Broker Flow, Claims and MFA"]
    end

    subgraph Tokens["Domain 4: Scoped Tokens and Service Auth"]
        UC_TOK["UC-TOK-01..04: Human JWT, Service JWT, Sync Client and OBO"]
    end

    subgraph Lifecycle["Domain 5: Profile Lock, Revocation and Emails"]
        UC_LIFE["UC-LIFE-01..03: Attribute Lock, Sync Logout and Locale Email"]
    end

    subgraph Themes["Domain 6: CSP Themes and Legacy Purge"]
        UC_THM["UC-THM-01..04: Login, Email, Per-Tenant Branding and Legacy Purge"]
    end

    DevOps --> UC_KCIMG
    DevOps --> UC_THM
    PlatformAdmin --> UC_REALM
    PlatformAdmin --> UC_TOK
    SyncEngine --> UC_REALM
    SyncEngine --> UC_TOK
    SyncEngine --> UC_LIFE
    HumanUser --> UC_FED
    HumanUser --> UC_TOK
    HumanUser --> UC_THM
    SvcClient --> UC_TOK
    Gateway --> UC_TOK
    Gateway --> UC_REALM
```

---

## 5. Detailed Use Cases (`23` Total)

---

### Domain 1: Quarkus 26.0.5 Container Runtime, Deployment & CI (`UC-KCIMG` — 4 Use Cases)

#### `UC-KCIMG-01`: Build Immutable Quarkus 26.0.5 Container Image
* **Actor:** Platform Operator / CI Pipeline · **Artifact:** `awgment-keycloak/Dockerfile`
* **Main Flow:**
  1. Stage 1 (`quay.io/keycloak/keycloak:26.0.5`) copies only modernized `themes/awgment` into `/opt/keycloak/themes/awgment` (no WildFly XML, EARs, legacy SPI JARs, or private keys) and runs `/opt/keycloak/bin/kc.sh build --db=postgres --health-enabled=true --metrics-enabled=true --features-disabled=organization`.
  2. Stage 2 (`quay.io/keycloak/keycloak:26.0.5`) copies `/opt/keycloak/` from Stage 1, enforces non-root `USER 1000`, sets `ENTRYPOINT ["/opt/keycloak/bin/kc.sh"]`, and defaults `CMD ["start", "--optimized"]`.
  3. Produces a reproducible image with zero runtime build overhead and minimal attack surface.

#### `UC-KCIMG-02`: Run Local Development Stack (`docker compose` + PostgreSQL 16 + Mailpit)
* **Actor:** Developer · **Artifacts:** `docker-compose.yml`, Sanitized Realm Imports, `docker.env.example`
* **Main Flow:**
  1. Boots PostgreSQL 16 (`keycloak` DB), Mailpit (`1025`/`8025`), and Keycloak 26 (`start-dev --import-realm`) with `KC_HEALTH_ENABLED=true` and `KC_FEATURES_DISABLED=organization`.
  2. Auto-imports local dev realms (`platform`, `acme`, `mock-entra`) wired to Mailpit SMTP (`host=mailpit`, `port=1025`).
  3. Exposes readiness on port `9000` (`/health/ready`) and OIDC endpoints on `8080` (`/realms/<realm>/.well-known/openid-configuration`).

#### `UC-KCIMG-03`: Deploy Hardened Kubernetes Workload
* **Actor:** Platform Operator · **Artifact:** Kubernetes Deployment & Service Manifests (`k8s/`)
* **Main Flow:**
  1. Configures HTTP port `8080` and management port `9000` with `startupProbe` (`/health/started`), `readinessProbe` (`/health/ready`), and `livenessProbe` (`/health/live`).
  2. Injects DB credentials, bootstrap admin credentials, `KC_HOSTNAME`, and `KC_PROXY_HEADERS=xforwarded` strictly from Kubernetes `Secret` / non-secret `ConfigMap` separation.
  3. Enforces pod/container `securityContext` (`runAsNonRoot: true`, `allowPrivilegeEscalation: false`, `capabilities.drop: ["ALL"]`) and explicit CPU/memory `requests` and `limits`.

#### `UC-KCIMG-04`: Automated CI Build, Vulnerability Scan & Realm-Import Smoke Verification
* **Actor:** CI Pipeline · **Artifact:** GitHub Actions / CI Workflow (replacing EOL `cimg/openjdk:11.0.11` CircleCI stub)
* **Main Flow:**
  1. Builds the `awgment-keycloak` Quarkus 26.0.5 Docker image and fails if any legacy WildFly/SPI/key artifact or external CDN URL is present.
  2. Runs container vulnerability scanning and boots an ephemeral PostgreSQL 16 + Keycloak 26 container importing sanitized realm templates.
  3. Verifies `/health/ready` (`200 OK`) and executes `KeycloakRealmContractVerifier` against the live imported tenant realm before publishing any image tag.

---

### Domain 2: Multi-Tenant Realm Lifecycle & Contract Compliance (`UC-REALM` — 4 Use Cases)

#### `UC-REALM-01`: Provision Hardened Platform Control Realm (`platform`)
* **Actor:** Platform Operator / Bootstrap Automation
* **Main Flow:**
  1. Creates or imports `platform` realm with `registrationAllowed=false`, `verifyEmail=true`, `bruteForceProtected=true`, `sslRequired=external` (production), `accessTokenLifespan=300`, and login/admin audit events enabled.
  2. Registers `awgment-account` (`bearerOnly=true`) with role `awgment-platform-admin`, and `awgment-platform-cli` with `oidc-audience-mapper` (`aud=awgment-account`) and explicit redirect URIs.
  3. Ensures `default-roles-platform` carries zero Awgment functional permissions.

#### `UC-REALM-02`: Provision Compliant Tenant Realm (`<tenantId>`)
* **Actor:** Platform Admin / `awgment-app-account` (`UC-TENANT-01`)
* **Main Flow:**
  1. Instantiates `<tenantId>` realm from the sanitized v2 tenant template (`loginTheme=awgment`, `emailTheme=awgment`, `internationalizationEnabled=true`, `defaultLocale=en`, `duplicateEmailsAllowed=false`, `bruteForceProtected=true`, `accessTokenLifespan=300`).
  2. Configures Declarative User Profile, `first-broker-login-no-email-link` flow, `awgment-account`, `awgment-app-client`, `awgment-web`, `awgment-service-client`, and least-privilege `awgment-admin-sync`.
  3. Seeds initial `awgment-account-admin` approver without committing static credentials to Git.

#### `UC-REALM-03`: Pre-Activation Realm Contract Verification Gate
* **Actor:** `awgment-app-account` (`KeycloakRealmContractVerifier`)
* **Main Flow:**
  1. Fetches realm settings, Declarative User Profile JSON, authentication flows, enabled IdPs + mappers, clients + protocol mappers, and default roles/groups via `awgment-admin-sync`.
  2. Rejects tenant activation/reactivation (`502 UPSTREAM_IDENTITY_PROVIDER_ERROR`) if any Section 3 invariant fails (e.g., `awgment-platform-admin` defined in tenant realm, `accessTokenLifespan > 300`, missing `aud`/`identity_provider`/`idp_tenant_id`/`awgment_status`/`userId` mappers, or user-editable `awgment_status`).
  3. Admits traffic in `public.tp_tenant` only when zero violations remain.

#### `UC-REALM-04`: Platform-Wide Tenant Realm Suspension & Reactivation
* **Actor:** Platform Admin via `awgment-app-account` (`UC-TENANT-04`)
* **Main Flow (Suspend):** Calls `KeycloakAdminRealmClient.setRealmEnabled(tenantId, false)`, immediately halting new logins, authorization codes, client-credentials grants, and refresh-token exchanges across the realm.
* **Main Flow (Reactivate):** Re-enables the realm (`enabled=true`) and re-runs `UC-REALM-03` (`KeycloakRealmContractVerifier`); if verification fails, keeps the tenant `SUSPENDED` in PostgreSQL (and re-disables if needed).

---

### Domain 3: Enterprise IdP Federation, Safe Broker Login & Local MFA (`UC-FED` — 4 Use Cases)

#### `UC-FED-01`: Configure Single-Tenant Enterprise IdP (Single or Multi-Entra-ID per Realm)
* **Actor:** Tenant Approver / Platform Operator
* **Main Flow:**
  1. Registers one or more IdPs using allowlisted providers (`oidc`, `keycloak-oidc`, `microsoft`, `google`, `saml`).
  2. Pins each IdP to a single-tenant issuer/tenant/domain (e.g., for **multiple Microsoft Entra ID tenants** within one Awgment tenant realm, configure separate `oidc` IdPs such as `entra-corp-a` with `https://login.microsoftonline.com/<ENTRA_TID_A>/v2.0` and `entra-corp-b` with `https://login.microsoftonline.com/<ENTRA_TID_B>/v2.0`, or specific Google `hostedDomain` — **never** combine multiple Entra tenants into `/common`, `/organizations`, `/consumers`, or `*`).
  3. Enforces `validateSignature=true` (OIDC), `useJwksUrl=true`, `syncMode=FORCE`, and binds `firstBrokerLoginFlowAlias = "first-broker-login-no-email-link"`.
  4. For multi-Entra-ID realms, maps each IdP's `tid` claim via `oidc-user-session-note-idp-mapper` (`syncMode=FORCE`) into session note `tid` (sharing `awgment-web`'s `tid -> idp_tenant_id` protocol mapper), registers each `(idp_alias, external_tenant_id)` independently in `tp_trusted_idp` and `(domain_name, idp_alias)` in `tp_domain_allowlist`, and configures Enterprise Application assignment (`Assignment required = Yes`) so Entra B2B guests or cross-IdP email collisions fail closed rather than auto-approving or linking.
  5. Supports multi-IdP login routing via IdP buttons on `themes/awgment/login`, direct `kc_idp_hint=<idp_alias>` authorization-request hints, or optional email-domain Home Realm Discovery (HRD) without enabling Keycloak's `organization` feature.
  6. **Isolation Boundary:** Multi-Entra-ID brokering in one realm applies solely to subsidiaries/domains sharing one Awgment tenant schema (`tenant_<id>`); separate customer tenants MUST still use separate Keycloak realms.

#### `UC-FED-02`: Execute Safe First Broker Login Without Automatic Email Linking
* **Actor:** Federated `EXTERNAL_IDP` User
* **Main Flow:**
  1. User completes SSO at the upstream Enterprise IdP and returns to Keycloak's broker endpoint.
  2. Keycloak executes `first-broker-login-no-email-link` (`idp-create-user-if-unique` ONLY; `idp-auto-link`, `idp-confirm-link`, `idp-detect-existing-broker-user`, and `idp-email-verification` are excluded).
  3. If a distinct local or differently federated Keycloak account already holds the email, Keycloak rejects silent linking rather than merging accounts across identity sources; new federated identities get a fresh `sub` with zero default Awgment roles for `awgment-app-account` JIT binding/quarantine.

#### `UC-FED-03`: Stamp Unforgeable `identity_provider` & `idp_tenant_id` Session-Note Claims
* **Actor:** Keycloak Broker + Protocol Mapper Pipeline
* **Main Flow:**
  1. On brokered login, `oidc-user-session-note-idp-mapper` (`syncMode=FORCE`) copies the upstream tenant claim (e.g., Entra `tid` or Google `hd`) into a Keycloak user-session note.
  2. `awgment-web` protocol mappers (`oidc-usersessionmodel-note-mapper`) emit `identity_provider` and `idp_tenant_id` into access and ID tokens.
  3. Local logins do not trigger broker mappers, leaving `identity_provider` absent so `awgment-app-account` (`UC-AUTH-02`) cleanly distinguishes `EXTERNAL_IDP` from `KEYCLOAK_LOCAL`.

#### `UC-FED-04`: Local Authentication, Email Verification & Native Keycloak MFA
* **Actor:** `KEYCLOAK_LOCAL` User
* **Main Flow:**
  1. When local login/self-registration is enabled, Keycloak enforces `verifyEmail = true` (`VERIFY_EMAIL` required action) before issuing usable tokens.
  2. Enforces realm `bruteForceProtected = true` lockout policies against credential stuffing.
  3. Supports native Keycloak 26 MFA (`CONFIGURE_TOTP` / WebAuthn passkeys) in place of the decommissioned custom Twilio/AWS SNS SMS OTP EAR.

---

### Domain 4: Scoped Token Issuance, Service Accounts & Sync Client (`UC-TOK` — 4 Use Cases)

#### `UC-TOK-01`: Issue Short-Lived Scoped Human Access Tokens
* **Actor:** Authenticated User via `awgment-web` / `awgment-platform-cli`
* **Main Flow:**
  1. Exchanges Authorization Code (+ PKCE) for tokens with `accessTokenLifespan <= 300` seconds.
  2. Emits `iss`, `aud` (`awgment-account`), `azp` (client ID), `awgment_status`, `userId`, `groups`, `resource_access.awgment-account.roles`, and (if federated) `identity_provider` + `idp_tenant_id`.
  3. When a user logs in for the first time with `awgment_status` absent, the API Gateway rejects all routes except `POST /accounts/v2/onboarding/session`; once synced to `ACTIVE`, the client refreshes its token (`tokenRefreshRequired=true`) to obtain `awgment_status="ACTIVE"`.

#### `UC-TOK-02`: Issue Unforgeable Confidential Service-Account Tokens
* **Actor:** Backend Service (`awgment-service-client`)
* **Main Flow:**
  1. Authenticates via OAuth 2.0 `client_credentials` using confidential client secret/private-key JWT (`standardFlowEnabled=false`, `directAccessGrantsEnabled=false`).
  2. Keycloak stamps `client_id = "<client>"`, matching `azp = "<client>"`, and `aud = "awgment-account"`.
  3. `ServiceAccountPrincipalDetector` and `JwtAuthorizedPartyValidator` verify both `client_id == azp` and allowlist membership, preventing human users with spoofed `preferred_username = "service-account-*"` from bypassing human gatekeeping or matching `Rules.SYSTEM`.

#### `UC-TOK-03`: Operate Least-Privilege `awgment-admin-sync` Client
* **Actor:** `awgment-app-account` Outbox Worker & Sync Services
* **Main Flow:**
  1. Authenticates via `awgment-admin-sync` (or bootstrap `master` admin client) using bounded HTTP timeouts (`connectTimeout <= 5s`, `readTimeout <= 8s`).
  2. Performs idempotent user/group/role convergence (`RECONCILE_USER`, `RECONCILE_GROUP`), stamping `awgment_sync_version`, `awgment_status`, `userId`, and `locale`, and querying realm contracts.
  3. Holds only the minimum required `realm-management` roles (no `impersonation` or `manage-authorization`).

#### `UC-TOK-04`: Support RFC 8693 Token Exchange (On-Behalf-Of) Readiness
* **Actor:** Delegated Backend Services & Future AI Agent / Camel Integrations
* **Main Flow:**
  1. Supports Keycloak 26 standard Token Exchange / `act` (actor) + `sub` (subject) semantics when enabled per allowlisted confidential client.
  2. Ensures exchanged tokens retain `aud=awgment-account`, `azp`, and `awgment_status` so `awgment-app-account` (`UC-ACL-06` and future AI agents) can enforce fail-closed subject authorization without raw credential sharing.

---

### Domain 5: User Attribute Protection, Synchronous Revocation & Action Emails (`UC-LIFE` — 3 Use Cases)

#### `UC-LIFE-01`: Enforce Admin-Only Write Protection on Governed User Attributes
* **Actor:** Human User (attacker/self-service) vs. `awgment-admin-sync`
* **Main Flow:**
  1. Any end-user attempt to modify `awgment_status`, `userId`, `awgment_sync_version`, `locale`, or unmanaged custom attributes via Account Console or Keycloak User Profile API is rejected (`403` / validation error) by `declarative-user-profile`.
  2. Only `awgment-admin-sync` / realm admins can mutate these attributes during `RECONCILE_USER` and `UC-AUTH-02` / `UC-AUTH-05`.

#### `UC-LIFE-02`: Execute Synchronous User Disable, Status Stamp & Session Logout
* **Actor:** `awgment-app-account` (`UC-USER-04` Disable, `UC-AUTH-06` Reject)
* **Main Flow:**
  1. Within a 5-second synchronous deadline after PostgreSQL commits `DISABLED` or `REJECTED`, `awgment-admin-sync` updates Keycloak user `enabled = false`, stamps `awgment_status = DISABLED|REJECTED` + `awgment_sync_version`, and invokes Keycloak admin `logout()` to invalidate all active SSO and refresh-token sessions.
  2. Subsequent refresh-token attempts fail immediately at Keycloak; existing short-lived access tokens expire within `<= 5 minutes` (or `0s` with optional Gateway denylist).

#### `UC-LIFE-03`: Deliver Localized `execute-actions-email` Invites & Password Resets
* **Actor:** `awgment-app-account` (`UC-KC-05`, `UC-KC-06`, `UC-KC-07`, `SEND_ACTION_EMAIL`)
* **Main Flow:**
  1. `RECONCILE_USER` syncs the user's BCP-47 `locale` from `tp_user.locale` to Keycloak's `locale` user attribute.
  2. When `awgment-admin-sync` invokes `execute-actions-email` (`["UPDATE_PASSWORD"]` or `["UPDATE_PASSWORD", "VERIFY_EMAIL"]`) with configured `lifespan`, Keycloak renders the email using `themes/awgment/email` in the user's `locale` (falling back to realm `defaultLocale`) and delivers it over configured TLS SMTP (or Mailpit in local dev).
  3. Never generates, transmits, or logs plaintext passwords.

---

### Domain 6: Modernized CSP-Compliant Themes & Legacy Decommissioning (`UC-THM` — 4 Use Cases)

#### `UC-THM-01`: Render Modernized CSP-Compliant `awgment` Login Theme
* **Actor:** Tenant Human User
* **Main Flow:**
  1. Extends Keycloak 26 `keycloak.v2` (PatternFly 5) in `themes/awgment/login` with Awgment branding assets served strictly locally from `${url.resourcesPath}`.
  2. Removes jQuery 3.5.1, Cloudinary external bucket JS (`custom.js`), PatternFly 3 / Zocial CSS references, inline `onclick` handlers, retired Camunda/Rule/Case Modeler copy, and legacy `Send OTP` / `Enter Password` buttons.
  3. Renders IdP login buttons cleanly for `EXTERNAL_IDP` realms and localized messages when `internationalizationEnabled=true`.

#### `UC-THM-02`: Render Localized Self-Contained `awgment` Email Theme
* **Actor:** Keycloak Email Renderer
* **Main Flow:**
  1. Provides `themes/awgment/email` (`parent=base`) with localized message bundles (`en`, `fr`, `ja`, extensible) for `executeActions`, `password-reset`, and `email-verification`.
  2. Contains zero external stylesheet/font/image fetches (no Google Fonts `<link>` tags) and uses accessible responsive HTML + plain-text fallbacks.

#### `UC-THM-03`: Decommission Legacy WildFly Configs, Retired SPIs, Keys & Customer Themes
* **Actor:** Platform Engineering (Phase 7 Cleanup)
* **Main Flow:**
  1. Removes `config/standalone.xml`, `standalone/deployments/ts_awgment_user_register_spi.jar` (retiring `/internal/v1/users/create` and removing its committed RSA-4096 keypair), `ear-project-1.0.ear`, `otp-and-password-authenticator-jar-with-dependencies.jar`, `apple-social-identity-provider-1.0.2.jar`, `imports/techsophy-platform.json`, and plaintext `docker.env`.
  2. Removes non-core customer/demo themes (`mafkeycloak`, `emp360`, `playground`, `ticketing`) and broken v1 `account`/`admin`/`welcome` overrides.
  3. Updates `README.md` and `.gitignore` to document the Quarkus 26.0.5 build, environment variables, realm contract verification, and local Mailpit runbook.

#### `UC-THM-04`: Per-Tenant Config-Driven Login Page Branding (`themes/awgment` + Realm Attributes)
* **Actor:** Tenant / Platform Admin (configuring realm attributes) & Tenant Human User (viewing branded login page)
* **Main Flow:**
  1. Admin sets validated `awgment.brand.*` realm attributes on `<tenantId>` (see Section 3.5) without rebuilding or redeploying the `awgment-keycloak` container image.
  2. During login-form rendering, the Keycloak 26 Jakarta EE `LoginFormsProvider` branding resolver reads only the allowlisted `awgment.brand.*` keys from the current realm.
  3. Validates color attributes against `^#[0-9A-Fa-f]{6}$` and URLs against `https://` + the configured `AWGMENT_BRAND_ALLOWED_ORIGINS` allowlist (rejecting `javascript:`, `data:`, non-HTTPS, and unapproved external hosts), and emits CSP-aligned `img-src` headers.
  4. Injects an immutable sanitized `awgmentBrand` bean into `themes/awgment/login` (`keycloak.v2`), rendering text strictly HTML-escaped (zero raw HTML/CSS/JS) and binding colors via CSS custom properties (`--awgment-primary-color`, `--awgment-accent-color`).
  5. When any `awgment.brand.*` attribute is absent or fails validation, falls back gracefully to default Awgment branding without breaking authentication.

---

## 6. Decommissioned Legacy Assets Inventory (`legacy-v1-baseline`)

| Legacy Artifact (`awgment-keycloak`) | Reason for Decommissioning | Modernized Replacement |
| :--- | :--- | :--- |
| `Dockerfile` (`jboss/keycloak:11.0.2`) & `config/standalone.xml` | WildFly/JBoss 11 EOL; XML config unsupported on Quarkus 26 | Multi-stage `quay.io/keycloak/keycloak:26.0.5` (`kc.sh build` / `start --optimized`) + `KC_*` env vars |
| `standalone/deployments/ts_awgment_user_register_spi.jar` | Keycloak 6.0.1 push SPI calling retired `/internal/v1/users/create`; **embeds RSA-4096 private key in JAR** | Removed; replaced by `POST /accounts/v2/onboarding/session` JIT staging + coalesced outbox; compromised keypair retired |
| `standalone/deployments/providers/ear-project-1.0.ear` & `otp-and-password-authenticator-jar-with-dependencies.jar` | 31 MB WildFly EAR + shaded Twilio/AWS SNS/Spring WebFlux SMS OTP SPI (EARs unsupported in Quarkus) | Removed; native Keycloak 26 TOTP / WebAuthn MFA |
| `standalone/deployments/providers/apple-social-identity-provider-1.0.2.jar` | WildFly/Angular v1 provider SPI; `apple` not in allowlisted enterprise providers | Removed (if ever needed later, must use a Jakarta EE / KC 26 provider + verifier approval) |
| `imports/techsophy-platform.json` | Single legacy realm with `camunda-identity-service`, wildcard `redirectUris`/`webOrigins` (`*`), `idp-confirm-link`, disabled brute-force/events, no Declarative User Profile | Sanitized `platform` and `<tenantId>` realm templates matching `KeycloakRealmContractVerifier` |
| `docker.env` | WildFly env vars (`JBOSS_HOME`, `DB_VENDOR`, `KEYCLOAK_IMPORT`) + hardcoded passwords | `.env.example` / `KC_*` template with zero committed secrets |
| `themes/{mafkeycloak,emp360,playground,ticketing}` | 77 MB of customer/demo themes + Angular/Flash `node_modules` | Removed from core OSS repository; per-tenant branding served safely via `UC-THM-04` (`awgment.brand.*` realm attributes inside `themes/awgment`) |
| `themes/awgment/{account,admin,welcome}` & `login/resources/js/{custom.js,jquery.js}` | Broken PatternFly 3 / Angular v1 overrides, Cloudinary external JS, jQuery 3.5.1, hardcoded `/auth` URLs | Built-in KC 26 Account v3 / Admin v2; clean `themes/awgment/login` (`keycloak.v2`) + `UC-THM-04` realm-attribute branding & `email` |

---

## 7. Complete Use Case Traceability Matrix (`23` Use Cases)

| Domain | Count | Use Case IDs | Primary Artifacts / Interfaces |
| :--- | :---: | :--- | :--- |
| **1. Quarkus Image, Runtime & CI** | 4 | `UC-KCIMG-01` .. `UC-KCIMG-04` | `Dockerfile`, `docker-compose.yml`, K8s manifests, CI workflow |
| **2. Multi-Tenant Realms & Contract** | 4 | `UC-REALM-01` .. `UC-REALM-04` | `platform` & tenant templates, `KeycloakRealmContractVerifier`, `KeycloakAdminRealmClient` |
| **3. Enterprise IdPs & MFA** | 4 | `UC-FED-01` .. `UC-FED-04` | `identityProviders`, `first-broker-login-no-email-link`, session-note mappers, `VERIFY_EMAIL`/TOTP |
| **4. Scoped Tokens & Service Auth** | 4 | `UC-TOK-01` .. `UC-TOK-04` | `awgment-web`, `awgment-service-client`, `awgment-admin-sync`, `ServiceAccountPrincipalDetector` |
| **5. Profile Lock, Revocation & Emails** | 3 | `UC-LIFE-01` .. `UC-LIFE-03` | `declarative-user-profile`, `logout()` + `enabled=false`, `execute-actions-email` + `locale` |
| **6. CSP Themes & Legacy Purge** | 4 | `UC-THM-01` .. `UC-THM-04` | `themes/awgment/{login,email}`, `awgment.brand.*` resolver, legacy artifact removal, `README.md` |
| **Total** | **23** | | |

---

## 8. Mandatory Security, Contract & VAPT Acceptance Scenarios (Phase 7 Release Gate)

Every Phase 7 implementation MUST pass automated integration/container verification proving these 8 scenarios before release sign-off:

1. **Immutable Non-Root Container & Probe Isolation:** Built `awgment-keycloak` image runs as non-root UID `1000`, exposes `/health/live`, `/health/ready`, `/health/started`, and `/metrics` only on port `9000`, and contains zero legacy `.ear`/`.jar` SPIs, `standalone.xml`, or RSA private keys.
2. **Realm Contract Verifier Gate (Positive & Fail-Closed Negative):** Live Testcontainers import of `platform` and sanitized tenant realm templates passes `KeycloakRealmContractVerifier`; mutating any invariant (e.g., `accessTokenLifespan=301`, `awgment-platform-admin` on tenant realm, user-editable `awgment_status`, `/common` issuer, or missing `aud`/`idp_tenant_id` mapper) fails verification (`502`) and prevents tenant activation.
3. **Declarative User Profile Tamper Resistance:** An authenticated end user attempting to `PUT`/`POST` `awgment_status=ACTIVE`, `userId`, `awgment_sync_version`, or an unmanaged attribute via Keycloak Account API is rejected, leaving admin-managed attributes intact.
4. **Single-Tenant IdP & Anti-Account-Takeover Broker Flow:** Logging in via `mock-entra` with matching `tid` succeeds and emits `identity_provider` + `idp_tenant_id`; logging in with a foreign `tid` is rejected by `awgment-app-account`; logging in via broker with an email already belonging to a `KEYCLOAK_LOCAL` user is blocked from silent linking by `first-broker-login-no-email-link`.
5. **Token Scoping & `azp`/`client_id` Anti-Spoofing:** Human user with `preferred_username="service-account-awgment-service-client"` lacks `client_id` and fails `ServiceAccountPrincipalDetector`; tokens from an unapproved client (even if `audience resolve` is enabled) fail `JwtAuthorizedPartyValidator`.
6. **Synchronous Revocation & Platform-Wide Realm Suspension:** Disabling a user stamps `enabled=false`, `awgment_status=DISABLED`, and revokes refresh sessions (`logout()`) so subsequent refresh-token grants fail immediately; suspending a tenant (`realm.enabled=false`) halts all token issuance and refresh grants across that tenant realm.
7. **Localized `execute-actions-email` Delivery via Mailpit:** Triggering `UC-KC-06`/`UC-KC-07` for users with `locale` set to `en`, `fr`, and `ja` delivers localized action emails to Mailpit containing zero plaintext passwords and working action links.
8. **Theme CSP, Per-Tenant Branding Safety & Zero-Secret / Zero-Wildcard Hygiene:** `themes/awgment` login pages return zero unapproved third-party network requests (no Cloudinary, Google Fonts, or external CDNs), zero inline `onclick` JS errors under strict CSP, and repository checks confirm zero wildcard `redirectUris`/`webOrigins` (`*`) or hardcoded credentials in committed production manifests/templates. Under `UC-THM-04`, two tenant realms render distinct logos/colors/copy from `awgment.brand.*` without image rebuild, an unconfigured tenant falls back to default Awgment branding, and malicious attribute values (`javascript:alert(1)`, non-allowlisted `https://evil.example/x.png`, CSS breakout `#000;background:url(...)`, `<script>` in `title`) are rejected/escaped and fall back safely under strict CSP.
