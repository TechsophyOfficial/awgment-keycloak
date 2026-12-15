#!/usr/bin/env python3
"""Live realm lifecycle checks against a running stack (see ci_smoke.sh).

Covers UC-REALM-03 (contract on the LIVE imported realms), UC-REALM-04 (suspend / reactivate semantics) and UC-TOK-04
(token exchange stays disabled by default).
Env: KC_BASE, KC_BOOTSTRAP_ADMIN_PASSWORD, AWGMENT_ADMIN_SYNC_SECRET, AWGMENT_SERVICE_CLIENT_SECRET, MOCK_ENTRA_USER_PASSWORD.
Mutates realm `acme` temporarily and restores it. Stdlib only. Exit 0 = all passed."""
import json, os, sys, urllib.parse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import it_federation as f
import verify_realm as vr

BASE, check, R = f.BASE, f.check, f.RESULTS
TOK = f"{BASE}/realms/acme/protocol/openid-connect/token"

def cc(client, secret, realm="acme"):
    s, _, b = f.req(f.opener(), f"{BASE}/realms/{realm}/protocol/openid-connect/token",
                    {"grant_type": "client_credentials", "client_id": client, "client_secret": secret})
    return s, (json.loads(b) if b.startswith("{") else {})

def refresh(rt):
    s, _, b = f.req(f.opener(), TOK, {"grant_type": "refresh_token", "client_id": "awgment-web", "refresh_token": rt})
    return s

def login_page_status():
    q = urllib.parse.urlencode({"client_id": "awgment-web", "response_type": "code", "scope": "openid", "redirect_uri": f.REDIRECT,
                                "code_challenge": "a" * 43, "code_challenge_method": "S256"})
    s, h, b = f.req(f.opener(), f"{BASE}/realms/acme/protocol/openid-connect/auth?{q}")
    return s, ("kc-form-login" in b or 'name="username"' in b)

def export(A, realm):
    s, r = f.adm(A, "POST", f"{realm}/partial-export?exportClients=true&exportGroupsAndRoles=true"); assert s == 200, s
    return r

def main():
    A = f.admin_token()
    # ---- UC-REALM-03: contract on the live realms ----------------------------------------------------------
    for realm, kind in (("acme", "tenant"), ("platform", "platform")):
        v = vr.verify(export(A, realm), kind, live=True)
        check(f"live realm '{realm}' satisfies the Section 3 contract", not v, "; ".join(v)[:300])
    s, cl = f.adm(A, "GET", "acme/clients?clientId=awgment-admin-sync"); cid = cl[0]["id"]
    s, sa = f.adm(A, "GET", f"acme/clients/{cid}/service-account-user")
    s, rm = f.adm(A, "GET", f"acme/users/{sa['id']}/role-mappings")
    granted = {r["name"] for r in (rm.get("clientMappings", {}).get("realm-management", {}).get("mappings", []))}
    check("live: awgment-admin-sync holds no impersonation/manage-authorization/manage-events", not (granted & {"impersonation", "manage-authorization", "manage-events"}), str(granted))
    check("live: awgment-admin-sync holds no awgment-* roles", "awgment-account" not in rm.get("clientMappings", {}), str(list(rm.get("clientMappings", {}))))

    # ---- UC-TOK-04: token exchange disabled by default ------------------------------------------------------
    s, _, b = f.req(f.opener(), f"{BASE}/admin/serverinfo", None, {"Authorization": "Bearer " + A})
    disabled = {x.upper() for x in json.loads(b).get("profileInfo", {}).get("disabledFeatures", [])} if s == 200 else set()
    check("server: TOKEN_EXCHANGE and ADMIN_FINE_GRAINED_AUTHZ (preview features) are disabled",
          {"TOKEN_EXCHANGE", "ADMIN_FINE_GRAINED_AUTHZ"} <= disabled, f"status={s} disabled={sorted(disabled)}")
    s, tk = cc("awgment-service-client", os.environ["AWGMENT_SERVICE_CLIENT_SECRET"])
    check("service client credentials work (baseline)", s == 200 and "access_token" in tk, str(s))
    xs, _, xb = f.req(f.opener(), TOK, {"grant_type": "urn:ietf:params:oauth:grant-type:token-exchange", "client_id": "awgment-service-client",
        "client_secret": os.environ["AWGMENT_SERVICE_CLIENT_SECRET"], "subject_token": tk["access_token"], "audience": "awgment-account"})
    check("RFC 8693 token-exchange grant is refused for the service client", xs >= 400 and "access_token" not in xb, f"{xs} {xb[:120]}")
    check("exported realm sets no per-client token-exchange permission/attribute",
          not any("token.exchange" in k.lower() for c in export(A, "acme")["clients"] for k in (c.get("attributes") or {}) if str((c["attributes"])[k]).lower() == "true"))

    # ---- UC-REALM-04: suspend / reactivate -----------------------------------------------------------------
    pw = os.environ["MOCK_ENTRA_USER_PASSWORD"]
    code, err, ver = f.broker_login("mock-entra", "alice", pw)
    s, utok = f.exchange(code, ver) if code else (0, {})
    rt = utok.get("refresh_token")
    check("baseline: a user session with a refresh token exists", bool(rt), err or "")
    s, sync = cc("awgment-admin-sync", os.environ["AWGMENT_ADMIN_SYNC_SECRET"]); st = sync.get("access_token")
    check("awgment-admin-sync obtains a token", s == 200 and bool(st), str(s))
    base_status, base_form = login_page_status()
    check("baseline: login page renders", base_status == 200 and base_form)
    try:
        s, _ = f.adm(st, "PUT", "acme", {"realm": "acme", "enabled": False})
        check("awgment-admin-sync can set realm.enabled=false via the Admin REST API", s == 204, str(s))
        ls, form = login_page_status()
        check("suspended realm: new logins are rejected (no login form)", not form and ls != 200, f"{ls} form={form}")
        s, _ = cc("awgment-service-client", os.environ["AWGMENT_SERVICE_CLIENT_SECRET"])
        check("suspended realm: client_credentials is rejected", s >= 400, str(s))
        s2 = refresh(rt) if rt else 0
        check("suspended realm: refresh_token exchange is rejected", s2 >= 400, str(s2))
        s, _ = cc("awgment-admin-sync", os.environ["AWGMENT_ADMIN_SYNC_SECRET"])
        check("suspended realm: a NEW awgment-admin-sync token cannot be issued (reactivation must use master/platform credentials)", s >= 400, str(s))
        # reactivation with the master-realm admin (the per-realm sync client is locked out by design)
        s, _ = f.adm(A, "PUT", "acme", {"realm": "acme", "enabled": True})
        check("reactivation via master admin API succeeds", s == 204, str(s))
        ls, form = login_page_status()
        check("reactivated realm: login page works again", ls == 200 and form)
        s, tk = cc("awgment-service-client", os.environ["AWGMENT_SERVICE_CLIENT_SECRET"])
        check("reactivated realm: client_credentials works again", s == 200 and "access_token" in tk, str(s))
        # re-enabling a NON-compliant realm must be caught by the contract gate
        f.adm(A, "PUT", "acme", {"realm": "acme", "enabled": False, "bruteForceProtected": False, "duplicateEmailsAllowed": True})
        f.adm(A, "PUT", "acme", {"realm": "acme", "enabled": True})
        v = vr.verify(export(A, "acme"), "tenant", live=True)
        check("drifted realm (bruteForce off, duplicate emails on) FAILS the contract gate after re-enable", any("bruteForce" in x for x in v) and any("duplicateEmails" in x for x in v), str(v))
    finally:
        f.adm(A, "PUT", "acme", {"realm": "acme", "enabled": True, "bruteForceProtected": True, "duplicateEmailsAllowed": False})
    v = vr.verify(export(A, "acme"), "tenant", live=True)
    check("realm restored to contract-compliant state", not v, str(v))
    print(f"\n{sum(R)}/{len(R)} checks passed"); return 0 if all(R) else 1
if __name__ == "__main__": sys.exit(main())
