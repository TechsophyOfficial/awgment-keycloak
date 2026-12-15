#!/usr/bin/env python3
"""Live federation checks against a running dev stack (docker compose up).

Env: KC_BASE (default http://localhost:8080), KC_BOOTSTRAP_ADMIN_PASSWORD, AWGMENT_ADMIN_SYNC_SECRET,
     MOCK_ENTRA_USER_PASSWORD. Stdlib only. Exit 0 = all passed.
Covers UC-FED-01..04: brokered login claims, kc_idp_hint routing, multi-Entra, claim-override resistance,
cross-IdP and local-account email collisions (no silent linking), required actions / brute force.
"""
import base64, hashlib, http.cookiejar, json, os, re, secrets, sys, urllib.error, urllib.parse, urllib.request
BASE = os.environ.get("KC_BASE", "http://localhost:8080").rstrip("/")
REDIRECT = os.environ.get("AWGMENT_WEB_REDIRECT_URI", "http://localhost:3000/*").rstrip("*") + "cb"   # must match the realm's registered pattern
RESULTS = []

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k): return None

class LocalhostPolicy(http.cookiejar.DefaultCookiePolicy):
    """Browsers send Secure cookies to http://localhost (secure context); Python's default policy does not."""
    def return_ok_secure(self, cookie, request): return True
LocalhostJar = lambda: http.cookiejar.CookieJar(policy=LocalhostPolicy())

def opener():
    return urllib.request.build_opener(NoRedirect, urllib.request.HTTPCookieProcessor(LocalhostJar()))
def req(op, url, data=None, headers=None, method=None):
    body = urllib.parse.urlencode(data).encode() if isinstance(data, dict) else data
    r = urllib.request.Request(url, data=body, headers=headers or {}, method=method)
    try: resp = op.open(r, timeout=30)
    except urllib.error.HTTPError as e: resp = e
    return resp.status if hasattr(resp, "status") else resp.code, dict(resp.headers), resp.read().decode("utf-8", "replace")
def jwt(t):
    p = t.split(".")[1]; return json.loads(base64.urlsafe_b64decode(p + "=" * (-len(p) % 4)))
def check(name, ok, detail=""):
    RESULTS.append(ok); print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail and not ok else ""))

def admin_token():
    s, _, b = req(opener(), f"{BASE}/realms/master/protocol/openid-connect/token",
        {"grant_type": "password", "client_id": "admin-cli", "username": "admin", "password": os.environ["KC_BOOTSTRAP_ADMIN_PASSWORD"]})
    return json.loads(b)["access_token"]
def adm(tok, method, path, obj=None):
    h = {"Authorization": "Bearer " + tok, "Content-Type": "application/json"}
    s, hd, b = req(opener(), f"{BASE}/admin/realms/{path}", json.dumps(obj).encode() if obj is not None else None, h, method)
    return s, (json.loads(b) if b.strip().startswith(("{", "[")) else b)

def broker_login(alias, user, password, extra=None, realm="acme", client_id="awgment-web", redirect=None):
    """Browser-style login. Returns (code|None, error|None, verifier)."""
    op = opener(); verifier = secrets.token_urlsafe(48); redirect = redirect or REDIRECT
    chall = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    q = {"client_id": client_id, "response_type": "code", "scope": "openid", "redirect_uri": redirect, "state": "s",
         "code_challenge": chall, "code_challenge_method": "S256"}
    if alias: q["kc_idp_hint"] = alias
    q.update(extra or {})
    url = f"{BASE}/realms/{realm}/protocol/openid-connect/auth?" + urllib.parse.urlencode(q)
    posted_creds = set()
    for _ in range(25):
        s, h, body = req(op, url)
        if s in (301, 302, 303, 307):
            url = urllib.parse.urljoin(url, h.get("Location") or h.get("location"))
            if url.startswith(redirect):
                p = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
                return (p.get("code", [None])[0], p.get("error", [None])[0], verifier)
            continue
        m = re.search(r'<form[^>]*id="kc-form-login"[^>]*action="([^"]+)"', body) or re.search(r'<form[^>]*action="([^"]+)"[^>]*id="kc-form-login"', body)
        if m and m.group(1) not in posted_creds:
            action = urllib.parse.urljoin(url, m.group(1).replace("&amp;", "&")); posted_creds.add(m.group(1))
            s, h, body = req(op, action, {"username": user, "password": password, "credentialId": ""})
            if s in (301, 302, 303, 307):
                url = urllib.parse.urljoin(action, h.get("Location") or h.get("location"))
                if url.startswith(redirect):
                    p = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
                    return (p.get("code", [None])[0], p.get("error", [None])[0], verifier)
                continue
        return (None, "page:" + re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", body))[:160], verifier)
    return (None, "too-many-redirects", verifier)

def exchange(code, verifier, realm="acme", client_id="awgment-web", redirect=None):
    s, _, b = req(opener(), f"{BASE}/realms/{realm}/protocol/openid-connect/token",
        {"grant_type": "authorization_code", "client_id": client_id, "code": code, "redirect_uri": redirect or REDIRECT, "code_verifier": verifier})
    return s, json.loads(b)

def main():
    pw = os.environ["MOCK_ENTRA_USER_PASSWORD"]; A = admin_token()
    ALICE_EMAIL = "alice@mock-entra.local"
    # --- start from a clean slate for alice
    s, users = adm(A, "GET", f"acme/users?email={ALICE_EMAIL}&exact=true")
    for u in users: adm(A, "DELETE", f"acme/users/{u['id']}")

    # 1. Brokered login via mock-entra (kc_idp_hint routing) with claim-override attempts in the request
    code, err, v = broker_login("mock-entra", "alice", pw, {"idp_tenant_id": "evil", "identity_provider": "evil", "awgment_status": "ACTIVE"})
    check("kc_idp_hint routes straight to the IdP and login completes", bool(code), err or "")
    if code:
        s, tok = exchange(code, v); d = jwt(tok["access_token"])
        check("access token: identity_provider == mock-entra", d.get("identity_provider") == "mock-entra", str(d.get("identity_provider")))
        check("access token: idp_tenant_id == mock tid (request params cannot override)", d.get("idp_tenant_id") == "11111111-1111-1111-1111-111111111111", str(d.get("idp_tenant_id")))
        check("access token: aud == awgment-account, azp == awgment-web, ttl <= 300", d.get("aud") == "awgment-account" and d.get("azp") == "awgment-web" and tok["expires_in"] <= 300)
        check("new federated user is quarantined: awgment_status absent, no roles", "awgment_status" not in d and not d.get("resource_access", {}).get("awgment-account"), json.dumps(d.get("resource_access")))
        sub1 = d["sub"]
        # 2. same identity logs in again -> same Keycloak user
        code2, err2, v2 = broker_login("mock-entra", "alice", pw)
        s, tok2 = exchange(code2, v2) if code2 else (0, {"access_token": "e.e.e"})
        check("returning federated user maps to the same Keycloak user", code2 is not None and jwt(tok2["access_token"])["sub"] == sub1, err2 or "")
    # 3. Multi-Entra: a different Entra tenant presenting the SAME email must not link/merge
    code3, err3, _ = broker_login("mock-entra-b", "alice", pw)
    check("cross-IdP email collision (entra-b, same email) is rejected, no code issued", code3 is None, err3 or "")
    s, users = adm(A, "GET", f"acme/users?email={ALICE_EMAIL}&exact=true")
    check("no merge: still exactly one user with that email", len(users) == 1, str(len(users)))
    if users:
        s, fids = adm(A, "GET", f"acme/users/{users[0]['id']}/federated-identity")
        check("existing user holds only the original IdP link (no entra-b link)", [f["identityProvider"] for f in fids] == ["mock-entra"], str(fids))
    # 4. Local account owns the email -> broker login must not silently link
    for u in users: adm(A, "DELETE", f"acme/users/{u['id']}")
    s, _ = adm(A, "POST", "acme/users", {"username": "alice-local", "email": ALICE_EMAIL, "emailVerified": True, "enabled": True, "firstName": "Local", "lastName": "Alice",
        "credentials": [{"type": "password", "value": "Tmp-pass-123", "temporary": False}]})
    code4, err4, _ = broker_login("mock-entra", "alice", pw)
    check("broker login with an email owned by a KEYCLOAK_LOCAL user is rejected (no auto-link)", code4 is None, err4 or "")
    s, lu = adm(A, "GET", "acme/users?username=alice-local&exact=true")
    s, fids = adm(A, "GET", f"acme/users/{lu[0]['id']}/federated-identity")
    check("local account was not linked to the IdP", fids == [], str(fids))
    adm(A, "DELETE", f"acme/users/{lu[0]['id']}")
    # 5. Unverified-email local user cannot obtain tokens; brute force locks out
    s, _ = adm(A, "POST", "acme/users", {"username": "dave", "email": "dave@acme.test", "emailVerified": False, "enabled": True, "requiredActions": ["VERIFY_EMAIL"],
        "credentials": [{"type": "password", "value": "Tmp-pass-123", "temporary": False}]})
    wc = adm(A, "GET", "acme/clients?clientId=awgment-web")[1][0]["id"]
    adm(A, "PUT", f"acme/clients/{wc}", {"directAccessGrantsEnabled": True})   # test-only toggle on this throwaway stack
    tp = lambda u, p: req(opener(), f"{BASE}/realms/acme/protocol/openid-connect/token", {"grant_type": "password", "client_id": "awgment-web", "username": u, "password": p})
    s, _, b = tp("dave", "Tmp-pass-123")
    check("pending VERIFY_EMAIL blocks token issuance", s == 400 and "not fully set up" in b, f"{s} {b[:120]}")
    s, _ = adm(A, "POST", "acme/users", {"username": "erin", "email": "erin@acme.test", "emailVerified": True, "enabled": True,
        "credentials": [{"type": "password", "value": "Tmp-pass-123", "temporary": False}]})
    for _ in range(6): tp("erin", "wrong-password")
    s, _, b = tp("erin", "Tmp-pass-123")
    check("brute force: correct password rejected after repeated failures (lockout)", s in (400, 401), f"{s} {b[:120]}")
    adm(A, "PUT", f"acme/clients/{wc}", {"directAccessGrantsEnabled": False})
    # 6. MFA building blocks are enabled
    s, ra = adm(A, "GET", "acme/authentication/required-actions")
    en = {r["alias"] for r in ra if r["enabled"]}
    check("native MFA required actions enabled (CONFIGURE_TOTP, webauthn-register, VERIFY_EMAIL)", {"CONFIGURE_TOTP", "webauthn-register", "VERIFY_EMAIL"} <= en, str(sorted(en)))
    # 7. flow contents
    s, ex = adm(A, "GET", "acme/authentication/flows/first-broker-login-no-email-link/executions")
    ids = [e["providerId"] for e in ex]
    check("flow executes only idp-create-user-if-unique", ids == ["idp-create-user-if-unique"], str(ids))
    print(f"\n{sum(RESULTS)}/{len(RESULTS)} checks passed"); return 0 if all(RESULTS) else 1
if __name__ == "__main__": sys.exit(main())
