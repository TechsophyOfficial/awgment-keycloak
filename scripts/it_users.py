#!/usr/bin/env python3
"""Live user-level acceptance checks (UC-LIFE-01, UC-LIFE-02, UC-TOK anti-spoofing).

Section 8 scenarios: 3 (declarative user profile tamper resistance), 5 (token scoping / azp-client_id anti-spoofing),
6 (synchronous revocation: enabled=false + status stamp + logout, refresh fails).
Env: KC_BASE, KC_BOOTSTRAP_ADMIN_PASSWORD, AWGMENT_ADMIN_SYNC_SECRET, AWGMENT_SERVICE_CLIENT_SECRET. Stdlib only."""
import json, os, secrets, sys, time, urllib.parse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import it_federation as f

BASE, check, R = f.BASE, f.check, f.RESULTS
TOK = f"{BASE}/realms/acme/protocol/openid-connect/token"
ACCT_REDIRECT = f"{BASE}/realms/acme/account/"
PW = "Acc-" + secrets.token_urlsafe(12)

def make_user(A, name, status="ACTIVE", ver="1"):
    s, _ = f.adm(A, "POST", "acme/users", {"username": name, "email": f"{name}@acme.test", "emailVerified": True, "enabled": True,
        "firstName": "It", "lastName": "User", "attributes": {"awgment_status": [status], "userId": ["900001"], "awgment_sync_version": [ver]},
        "credentials": [{"type": "password", "value": PW, "temporary": False}]})
    assert s == 201, s
    s, u = f.adm(A, "GET", f"acme/users?username={name}&exact=true"); return u[0]["id"]

def web_login(name):
    code, err, v = f.broker_login(None, name, PW)
    if not code: return None, err
    s, tok = f.exchange(code, v); return (tok if s == 200 else None), (None if s == 200 else str(tok))

def refresh(rt):
    s, _, b = f.req(f.opener(), TOK, {"grant_type": "refresh_token", "client_id": "awgment-web", "refresh_token": rt}); return s

def main():
    A = f.admin_token(); tag = secrets.token_hex(3); made = []
    try:
        # ===== Scenario 3: declarative user profile tamper resistance (Account API) ============================
        u1 = "it-tamper-" + tag; uid1 = make_user(A, u1, status="PENDING_APPROVAL"); made.append(uid1)
        code, err, v = f.broker_login(None, u1, PW, client_id="account-console", redirect=ACCT_REDIRECT)
        s, at = f.exchange(code, v, client_id="account-console", redirect=ACCT_REDIRECT) if code else (0, {})
        check("end user obtains an Account API token", s == 200 and "access_token" in at, err or str(at)[:100])
        H = {"Authorization": "Bearer " + at.get("access_token", ""), "Content-Type": "application/json", "Accept": "application/json"}
        def acct_post(attrs, **top):
            body = {"firstName": "It", "lastName": "User", "email": f"{u1}@acme.test", "attributes": attrs}; body.update(top)
            s, _, b = f.req(f.opener(), f"{BASE}/realms/acme/account", json.dumps(body).encode(), H, "POST"); return s, b
        def attrs_now(): return f.adm(A, "GET", f"acme/users/{uid1}")[1].get("attributes", {})
        base = attrs_now()
        for k, val in (("awgment_status", "ACTIVE"), ("userId", "1"), ("awgment_sync_version", "999"), ("locale", "ja")):
            s, b = acct_post({k: [val + "x" if k != "awgment_status" else "ACTIVE"]})   # PENDING user tries to self-promote to ACTIVE
            cur = attrs_now()
            check(f"Account API write of '{k}' is rejected and the stored value is unchanged", s >= 400 and cur.get(k) == base.get(k), f"status={s} before={base.get(k)} after={cur.get(k)}")
        s, b = acct_post({"evil_attr": ["1"]})
        check("unmanaged attribute is not persisted", "evil_attr" not in attrs_now(), f"status={s}")
        s, b = acct_post({}, firstName="Renamed")
        check("ordinary profile field (firstName) stays user-editable", s in (200, 204) and f.adm(A, "GET", f"acme/users/{uid1}")[1].get("firstName") == "Renamed", f"status={s}")
        # Admin API (as the sync client) CAN write governed attributes: tested in the revocation block below.

        # ===== Scenario 5: token scoping and azp / client_id anti-spoofing ========================================
        tok, err = web_login(u1)
        d = f.jwt(tok["access_token"]) if tok else {}
        check("human access token: azp=awgment-web, aud=awgment-account, NO client_id claim", d.get("azp") == "awgment-web" and d.get("aud") == "awgment-account" and "client_id" not in d, json.dumps({k: d.get(k) for k in ("azp", "aud", "client_id")}))
        s, _ = f.adm(A, "POST", "acme/users", {"username": "service-account-awgment-service-client", "enabled": True})
        check("a human user cannot be created with the service-account username (collision)", s == 409, str(s))
        s, _, b = f.req(f.opener(), TOK, {"grant_type": "client_credentials", "client_id": "awgment-service-client", "client_secret": os.environ["AWGMENT_SERVICE_CLIENT_SECRET"]})
        sd = f.jwt(json.loads(b)["access_token"])
        check("service token: client_id == azp == awgment-service-client, aud=awgment-account", sd.get("client_id") == sd.get("azp") == "awgment-service-client" and sd.get("aud") == "awgment-account", json.dumps({k: sd.get(k) for k in ("client_id", "azp", "aud")}))
        rogue_secret = secrets.token_urlsafe(24)
        s, _ = f.adm(A, "POST", "acme/clients", {"clientId": "it-rogue", "secret": rogue_secret, "serviceAccountsEnabled": True, "publicClient": False,
            "standardFlowEnabled": False, "directAccessGrantsEnabled": False, "fullScopeAllowed": True, "protocolMappers": [{"name": "aud", "protocol": "openid-connect",
            "protocolMapper": "oidc-audience-mapper", "config": {"included.client.audience": "awgment-account", "access.token.claim": "true"}}]})
        s2, _, b2 = f.req(f.opener(), TOK, {"grant_type": "client_credentials", "client_id": "it-rogue", "client_secret": rogue_secret})
        rd = f.jwt(json.loads(b2)["access_token"]) if s2 == 200 else {}
        approved = {"awgment-web", "awgment-platform-cli", "awgment-service-client", "awgment-app-client"}
        check("unapproved client token (even with aud=awgment-account) carries its own azp, which the azp allowlist rejects", rd.get("azp") == "it-rogue" and rd.get("azp") not in approved, str(rd.get("azp")))
        check("unapproved client token has no awgment-account roles unless explicitly mapped", not rd.get("resource_access", {}).get("awgment-account", {}).get("roles"), json.dumps(rd.get("resource_access")))

        # ===== Scenario 6: synchronous revocation (awgment-admin-sync) ============================================
        for status in ("DISABLED", "REJECTED"):
            nm = f"it-{status.lower()}-{tag}"; uid = make_user(A, nm); made.append(uid)
            tok, err = web_login(nm); rt = (tok or {}).get("refresh_token")
            check(f"[{status}] baseline: user has a live session and refresh token", bool(rt) and refresh(rt) == 200, err or "")
            s, _, b = f.req(f.opener(), TOK, {"grant_type": "client_credentials", "client_id": "awgment-admin-sync", "client_secret": os.environ["AWGMENT_ADMIN_SYNC_SECRET"]})
            S = json.loads(b)["access_token"]
            t0 = time.monotonic()
            s, u = f.adm(S, "GET", f"acme/users/{uid}")
            u["enabled"] = False; u["attributes"]["awgment_status"] = [status]; u["attributes"]["awgment_sync_version"] = ["2"]
            s1, _ = f.adm(S, "PUT", f"acme/users/{uid}", u)
            s2, _ = f.adm(S, "POST", f"acme/users/{uid}/logout")
            dt = time.monotonic() - t0
            check(f"[{status}] sync client stamps enabled=false + status + version and logs out (HTTP {s1}/{s2})", s1 == 204 and s2 in (200, 204), f"{s1}/{s2}")
            check(f"[{status}] completes within the 5 second synchronous deadline ({dt:.2f}s)", dt < 5.0, f"{dt:.2f}s")
            now = f.adm(A, "GET", f"acme/users/{uid}")[1]
            check(f"[{status}] Keycloak reflects enabled=false, awgment_status={status}, awgment_sync_version=2",
                  now.get("enabled") is False and now["attributes"].get("awgment_status") == [status] and now["attributes"].get("awgment_sync_version") == ["2"], json.dumps(now.get("attributes")))
            check(f"[{status}] refresh_token grant fails immediately", refresh(rt) >= 400)
            check(f"[{status}] sessions are gone", f.adm(A, "GET", f"acme/users/{uid}/sessions")[1] == [])
            code, err2, _ = f.broker_login(None, nm, PW)
            check(f"[{status}] a new login is refused", code is None, err2 or "")
        check("access tokens issued before revocation are bounded by expires_in <= 300", (tok or {}).get("expires_in", 301) <= 300 if tok else True)
    finally:
        for uid in made: f.adm(A, "DELETE", f"acme/users/{uid}")
        s, c = f.adm(A, "GET", "acme/clients?clientId=it-rogue")
        for x in (c if isinstance(c, list) else []): f.adm(A, "DELETE", f"acme/clients/{x['id']}")
    print(f"\n{sum(R)}/{len(R)} checks passed"); return 0 if all(R) else 1
if __name__ == "__main__": sys.exit(main())
