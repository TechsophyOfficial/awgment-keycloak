#!/usr/bin/env python3
"""Static Section-3 contract check for realm JSON files (stand-in for the
awgment-app-account KeycloakRealmContractVerifier; Keycloak-side config only).

Usage: verify_realm.py <realm.json> [--kind platform|tenant] [--live]
Exit 0 = compliant, 1 = violations (printed), 2 = usage error.
"""
import json, sys

FLOW = "first-broker-login-no-email-link"
ALLOWED_IDPS = {"oidc", "keycloak-oidc", "microsoft", "google", "saml"}
FORBIDDEN_AUTHENTICATORS = {"idp-auto-link", "idp-confirm-link", "idp-detect-existing-broker-user", "idp-email-verification"}
MULTI_TENANT_MARKERS = ("/common", "/organizations", "/consumers")

def verify_idps(r, v):
    def need(c, m):
        if not c: v.append(m)
    idps = r.get("identityProviders", []) or []
    flows = {f["alias"]: f for f in r.get("authenticationFlows", []) or []}
    if idps or r.get("authenticationFlows") is not None:
        f = flows.get(FLOW)
        need(f is not None, f"authentication flow {FLOW} missing")
        if f:
            auths = [e.get("authenticator") for e in f.get("authenticationExecutions", [])]
            need(auths == ["idp-create-user-if-unique"], f"{FLOW} must execute only idp-create-user-if-unique, found {auths}")
            need(not (set(auths) & FORBIDDEN_AUTHENTICATORS), f"{FLOW} contains forbidden authenticators {set(auths) & FORBIDDEN_AUTHENTICATORS}")
        need(r.get("firstBrokerLoginFlow") == FLOW, f"realm firstBrokerLoginFlow must be {FLOW}")
    mappers = r.get("identityProviderMappers", []) or []
    for i in idps:
        a, cfg = i.get("alias", "?"), i.get("config", {})
        need(i.get("providerId") in ALLOWED_IDPS, f"IdP {a}: provider {i.get('providerId')} not allowlisted")
        need(i.get("firstBrokerLoginFlowAlias") == FLOW, f"IdP {a}: firstBrokerLoginFlowAlias must be {FLOW}")
        need(i.get("linkOnly") is not True, f"IdP {a}: linkOnly not allowed")
        for k in ("issuer", "authorizationUrl", "tokenUrl", "jwksUrl", "tenantId"):
            val = str(cfg.get(k, ""))
            need(not any(m in val for m in MULTI_TENANT_MARKERS) and val not in ("common", "organizations", "consumers"), f"IdP {a}: multi-tenant endpoint in {k} ({val})")
        if i.get("providerId") in ("oidc", "keycloak-oidc", "microsoft", "google"):
            need(cfg.get("syncMode") == "FORCE", f"IdP {a}: syncMode must be FORCE")
            need(cfg.get("useJwksUrl") == "true", f"IdP {a}: useJwksUrl must be true")
        if i.get("providerId") in ("oidc", "keycloak-oidc"):
            need(cfg.get("validateSignature") == "true", f"IdP {a}: validateSignature must be true")
            need(bool(cfg.get("issuer")), f"IdP {a}: issuer must be pinned")
        if i.get("providerId") == "saml":
            need(cfg.get("validateSignature") == "true", f"IdP {a}: SAML validateSignature must be true")
        if i.get("providerId") == "google":
            hd = str(cfg.get("hostedDomain", "")).strip()
            need(hd not in ("", "*") and "*" not in hd, f"IdP {a}: google hostedDomain must be a concrete domain")
        if i.get("providerId") in ("oidc", "keycloak-oidc", "microsoft", "google"):
            ms = [m for m in mappers if m.get("identityProviderAlias") == a and m.get("identityProviderMapper") == "oidc-user-session-note-idp-mapper"]
            need(bool(ms), f"IdP {a}: oidc-user-session-note-idp-mapper missing")
            for m in ms:
                need(m.get("config", {}).get("syncMode") == "FORCE" and bool(m.get("config", {}).get("claims")), f"IdP {a}: session-note mapper needs syncMode FORCE and claims")

def verify(r, kind, live=False):
    """live=True: `r` is a partial-export of a RUNNING realm. Keycloak's built-in clients/roles (realm-management, account,
    default-roles-*, offline_access, ...) are ignored, and the service_account scope (added dynamically by Keycloak, not
    persisted) is not required; the token tests cover it."""
    v = []
    def need(c, m):
        if not c: v.append(m)
    name = r.get("realm", "")
    need(r.get("enabled") is True, "realm must be enabled")
    need(r.get("registrationAllowed") is False, "registrationAllowed must be false")
    need(r.get("bruteForceProtected") is True, "bruteForceProtected must be true")
    need(r.get("sslRequired") in ("external", "all"), "sslRequired must be external or all")
    need(1 <= r.get("accessTokenLifespan", 0) <= 300, "accessTokenLifespan must be 1..300")
    need(r.get("duplicateEmailsAllowed") is False, "duplicateEmailsAllowed must be false")
    need(r.get("internationalizationEnabled") is True, "internationalizationEnabled must be true")
    need(bool(r.get("defaultLocale", "").strip()), "defaultLocale must be non-blank")
    need(r.get("eventsEnabled") is True and r.get("adminEventsEnabled") is True, "login and admin events must be enabled")
    if r.get("registrationAllowed"): need(r.get("verifyEmail") is True, "verifyEmail required when registration allowed")
    need(not r.get("groups"), "no default groups allowed")
    need(live or "defaultRole" not in r or not r["defaultRole"].get("composites"), "default role must not carry composites")

    clients = {c["clientId"]: c for c in r.get("clients", [])}
    roles = {x["name"] for x in r.get("roles", {}).get("client", {}).get("awgment-account", [])}
    has_pa = "awgment-platform-admin" in roles
    if kind == "platform": need(has_pa, "platform realm must define awgment-platform-admin")
    else: need(not has_pa, "tenant realm must NOT define awgment-platform-admin")
    for cid, role_list in r.get("roles", {}).get("client", {}).items():
        if live and not cid.startswith("awgment-"): continue
        for ro in role_list: need(not ro.get("composite"), f"role {ro['name']} must not be composite")
    BUILTIN_REALM_ROLES = {"offline_access", "uma_authorization"}
    custom_realm = [x["name"] for x in r.get("roles", {}).get("realm", []) or []
                    if not (live and (x["name"] in BUILTIN_REALM_ROLES or x["name"] == f"default-roles-{name}"))]
    need(not custom_realm, "no custom realm roles allowed")

    acct = clients.get("awgment-account")
    need(acct is not None and acct.get("bearerOnly") is True, "awgment-account must exist and be bearerOnly")
    for c in clients.values():
        if c["clientId"].startswith("awgment-"): need(c.get("fullScopeAllowed") is False, f"{c['clientId']}: fullScopeAllowed must be false")
        for u in c.get("redirectUris", []): need(u != "*", f"{c['clientId']}: wildcard redirectUri '*'")
        for o in c.get("webOrigins", []): need(o != "*", f"{c['clientId']}: wildcard webOrigin '*'")
    def mappers(cid): return {m["protocolMapper"] + ":" + m["config"].get("claim.name", m["config"].get("included.client.audience", m["config"].get("user.session.note",""))) for m in clients.get(cid, {}).get("protocolMappers", [])}
    if kind == "platform":
        cli = clients.get("awgment-platform-cli")
        need(cli is not None, "awgment-platform-cli missing")
        if cli: need("oidc-audience-mapper:awgment-account" in mappers("awgment-platform-cli"), "awgment-platform-cli lacks aud mapper")
    else:
        web = clients.get("awgment-web")
        need(web is not None, "awgment-web missing")
        if web:
            need(web.get("directAccessGrantsEnabled") is False, "awgment-web: directAccessGrants must be disabled")
            need(web.get("standardFlowEnabled") is True, "awgment-web: standard flow required")
            need(web.get("attributes", {}).get("pkce.code.challenge.method") == "S256", "awgment-web: PKCE S256 required")
            m = mappers("awgment-web")
            for req in ("oidc-audience-mapper:awgment-account", "oidc-usersessionmodel-note-mapper:identity_provider",
                        "oidc-usersessionmodel-note-mapper:idp_tenant_id", "oidc-usermodel-attribute-mapper:awgment_status",
                        "oidc-usermodel-attribute-mapper:userId", "oidc-group-membership-mapper:groups"):
                need(req in m, f"awgment-web lacks mapper {req}")
        need("awgment-app-client" in clients and clients["awgment-app-client"].get("bearerOnly") is True, "awgment-app-client must exist and be bearerOnly")
        svc = clients.get("awgment-service-client")
        need(svc is not None, "awgment-service-client missing")
        if svc:
            need(svc.get("serviceAccountsEnabled") is True and svc.get("publicClient") is False, "service client must be confidential with service accounts")
            need(svc.get("standardFlowEnabled") is False and svc.get("directAccessGrantsEnabled") is False, "service client: interactive flows must be disabled")
            need("oidc-audience-mapper:awgment-account" in mappers("awgment-service-client"), "service client lacks aud mapper")
            need(live or "service_account" in svc.get("defaultClientScopes", []), "service client must include service_account scope (client_id claim)")
            need(any(m["client"] == "awgment-service-client" for m in r.get("clientScopeMappings", {}).get("awgment-account", [])), "service client lacks scope mapping to awgment-account roles")
        sync = clients.get("awgment-admin-sync")
        need(sync is not None and sync.get("serviceAccountsEnabled") is True, "awgment-admin-sync must be a service-account client")
        forbidden = {"impersonation", "manage-authorization", "manage-events"}
        for u in r.get("users", []):
            if u.get("serviceAccountClientId") == "awgment-admin-sync":
                granted = set(u.get("clientRoles", {}).get("realm-management", []))
                need(not (granted & forbidden), f"awgment-admin-sync holds forbidden roles {granted & forbidden}")
                need(not u.get("clientRoles", {}).get("awgment-account"), "awgment-admin-sync must hold no awgment-* roles")
        need(r.get("loginTheme") == "awgment" and r.get("emailTheme") == "awgment", "loginTheme/emailTheme must be awgment")
        # techsophy PPM clients (optional per realm; checked when present)
        pweb = clients.get("ppm-web")
        if pweb:
            need(pweb.get("publicClient") is True and pweb.get("standardFlowEnabled") is True, "ppm-web: public client with standard flow required")
            need(pweb.get("directAccessGrantsEnabled") is False and pweb.get("implicitFlowEnabled") is not True, "ppm-web: direct grants / implicit flow must be disabled")
            need(pweb.get("attributes", {}).get("pkce.code.challenge.method") == "S256", "ppm-web: PKCE S256 required")
            need(pweb.get("fullScopeAllowed") is False, "ppm-web: fullScopeAllowed must be false")
            need(any(m["protocolMapper"] == "oidc-audience-mapper" and m["config"].get("included.custom.audience") == "ppm-api"
                     for m in pweb.get("protocolMappers", [])), "ppm-web lacks aud=ppm-api mapper")
            need("basic" in pweb.get("defaultClientScopes", []), "ppm-web: 'basic' scope required (emits sub)")
        psync = clients.get("ppm-admin-sync")
        if psync:
            need(psync.get("serviceAccountsEnabled") is True and psync.get("publicClient") is False, "ppm-admin-sync must be a confidential service-account client")
            need(psync.get("standardFlowEnabled") is False and psync.get("directAccessGrantsEnabled") is False, "ppm-admin-sync: interactive flows must be disabled")
            need(psync.get("fullScopeAllowed") is False, "ppm-admin-sync: fullScopeAllowed must be false")
            allowed = {"manage-users", "view-users", "query-users"}
            for u in r.get("users", []):
                if u.get("serviceAccountClientId") == "ppm-admin-sync":
                    granted = set(u.get("clientRoles", {}).get("realm-management", []))
                    need(granted <= allowed, f"ppm-admin-sync may hold only {sorted(allowed)}, has {sorted(granted - allowed)}")
                    need(set(u.get("clientRoles", {})) <= {"realm-management"} and not u.get("realmRoles"), "ppm-admin-sync must hold no other roles")

    # Identity providers & broker flow (tenant realms)
    if kind == "tenant": verify_idps(r, v)
    for c in clients.values():
        if c["clientId"].startswith("awgment-") and not c.get("bearerOnly"):
            need("basic" in c.get("defaultClientScopes", []), f"{c['clientId']}: 'basic' scope required (emits sub)")

    # Declarative user profile
    comps = r.get("components", {}).get("org.keycloak.userprofile.UserProfileProvider", [])
    need(len(comps) == 1, "exactly one declarative user profile required")
    if comps:
        cfg = json.loads(comps[0]["config"]["kc.user.profile.config"][0])
        need(cfg.get("unmanagedAttributePolicy") in (None, "ADMIN_EDIT"), "unmanagedAttributePolicy must be unset or ADMIN_EDIT")
        attrs = {a["name"]: a for a in cfg.get("attributes", [])}
        for n in ("awgment_status", "userId", "awgment_sync_version", "locale"):
            need(n in attrs and attrs[n].get("permissions", {}).get("edit") == ["admin"], f"user profile: {n} must be edit=['admin']")
    return v

if __name__ == "__main__":
    args = sys.argv[1:]
    if not args: print(__doc__); sys.exit(2)
    path, kind = args[0], None
    if "--kind" in args: kind = args[args.index("--kind") + 1]
    r = json.load(open(path))
    kind = kind or ("platform" if r.get("realm") == "platform" else "tenant")
    viol = verify(r, kind, live="--live" in args)
    for m in viol: print(f"VIOLATION [{r.get('realm')}]: {m}")
    print(f"{path}: {'FAIL' if viol else 'OK'} ({kind})")
    sys.exit(1 if viol else 0)
