#!/usr/bin/env python3
"""Static Section-3 contract check for realm JSON files (stand-in for the
awgment-app-account KeycloakRealmContractVerifier; Keycloak-side config only).

Usage: verify_realm.py <realm.json> [--kind platform|tenant]
Exit 0 = compliant, 1 = violations (printed), 2 = usage error.
"""
import json, sys

def verify(r, kind):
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
    need("defaultRole" not in r or not r["defaultRole"].get("composites"), "default role must not carry composites")

    clients = {c["clientId"]: c for c in r.get("clients", [])}
    roles = {x["name"] for x in r.get("roles", {}).get("client", {}).get("awgment-account", [])}
    has_pa = "awgment-platform-admin" in roles
    if kind == "platform": need(has_pa, "platform realm must define awgment-platform-admin")
    else: need(not has_pa, "tenant realm must NOT define awgment-platform-admin")
    for role_list in r.get("roles", {}).get("client", {}).values():
        for ro in role_list: need(not ro.get("composite"), f"role {ro['name']} must not be composite")
    need(not r.get("roles", {}).get("realm"), "no custom realm roles allowed")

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
            need("service_account" in svc.get("defaultClientScopes", []), "service client must include service_account scope (client_id claim)")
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
    viol = verify(r, kind)
    for m in viol: print(f"VIOLATION [{r.get('realm')}]: {m}")
    print(f"{path}: {'FAIL' if viol else 'OK'} ({kind})")
    sys.exit(1 if viol else 0)
