#!/usr/bin/env python3
"""Live native-MFA check (UC-FED-04): TOTP enrolment + login with the built-in Keycloak authenticators (no SMS-OTP SPI).
Env: KC_BASE, KC_BOOTSTRAP_ADMIN_PASSWORD. Stdlib only. Exit 0 = all passed."""
import base64, hashlib, hmac, html, os, re, secrets, struct, sys, time, urllib.parse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import it_federation as f

BASE, check, R = f.BASE, f.check, f.RESULTS

def totp(secret_b32, t=None, step=30, digits=6):
    key = base64.b32decode(secret_b32.replace(" ", "").upper() + "=" * (-len(secret_b32.replace(" ", "")) % 8))
    c = struct.pack(">Q", int((t if t is not None else time.time()) // step))
    h = hmac.new(key, c, hashlib.sha1).digest(); o = h[-1] & 0xF
    return str((struct.unpack(">I", h[o:o + 4])[0] & 0x7FFFFFFF) % 10 ** digits).zfill(digits)

def forms(body):
    out = []
    for m in re.finditer(r"<form\b([^>]*)>(.*?)</form>", body, re.S | re.I):
        a = re.search(r'action="([^"]*)"', m.group(1)); fields = {}
        for i in re.finditer(r"<input\b([^>]*)>", m.group(2), re.I):
            n = re.search(r'name="([^"]*)"', i.group(1)); v = re.search(r'value="([^"]*)"', i.group(1)); ty = re.search(r'type="([^"]*)"', i.group(1))
            if n and (not ty or ty.group(1).lower() not in ("submit", "button", "checkbox", "radio") or v):
                fields[n.group(1)] = html.unescape(v.group(1)) if v else ""
        out.append((html.unescape(a.group(1)) if a else "", fields, m.group(2)))
    return out

def drive(op, user, pw, otp_fn=None, enroll=None, realm="acme"):
    """Browser-style login. otp_fn(): code for an OTP prompt; enroll(secret)->code for CONFIGURE_TOTP. Returns (code|None, last_page_text)."""
    ver = secrets.token_urlsafe(48); ch = base64.urlsafe_b64encode(hashlib.sha256(ver.encode()).digest()).rstrip(b"=").decode()
    q = {"client_id": "awgment-web", "response_type": "code", "scope": "openid", "redirect_uri": f.REDIRECT, "state": "s", "code_challenge": ch, "code_challenge_method": "S256"}
    url = f"{BASE}/realms/{realm}/protocol/openid-connect/auth?" + urllib.parse.urlencode(q); data = None; step = 0; otp_tries = 0
    for _ in range(20):
        s, h, b = f.req(op, url, data); data = None
        if s in (301, 302, 303, 307):
            url = urllib.parse.urljoin(url, h.get("Location") or h.get("location"))
            if url.startswith(f.REDIRECT): return urllib.parse.parse_qs(urllib.parse.urlparse(url).query).get("code", [None])[0], ""
            continue
        text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", b))
        fs = forms(b)
        if not fs: return None, text[:200]
        action, fields, inner = fs[0]; action = urllib.parse.urljoin(url, action); url = action
        if "password" in fields and "username" in fields or ("password" in fields and "login" in inner.lower() or 'id="password"' in inner):
            fields.update(username=user, password=pw) if "username" in fields else fields.update(password=pw)
        elif "totpSecret" in fields:
            sec = base64.b32encode(fields["totpSecret"].encode()).decode()   # the authenticator key is Base32 of the raw secret
            if not enroll: return None, "unexpected enrolment page"
            fields.update(totp=enroll(sec), userLabel="it-device")
        elif "otp" in fields:
            if not otp_fn: return None, "OTP requested: " + text[:100]
            otp_tries += 1
            if otp_tries > 1: return None, "OTP rejected (page re-rendered)"
            fields["otp"] = otp_fn()
        else: return None, text[:200]
        data = fields
    return None, "too many steps"

def main():
    A = f.admin_token(); nm = "it-mfa-" + secrets.token_hex(3); pw = "Mfa-" + secrets.token_urlsafe(10)
    s, _ = f.adm(A, "POST", "acme/users", {"username": nm, "email": f"{nm}@acme.test", "emailVerified": True, "enabled": True, "firstName": "M", "lastName": "F",
        "attributes": {"awgment_status": ["ACTIVE"], "userId": ["900100"], "awgment_sync_version": ["1"]},
        "requiredActions": ["CONFIGURE_TOTP"], "credentials": [{"type": "password", "value": pw, "temporary": False}]}); assert s == 201, s
    s, u = f.adm(A, "GET", f"acme/users?username={nm}&exact=true"); uid = u[0]["id"]
    try:
        s, ra = f.adm(A, "GET", "acme/authentication/required-actions")
        enabled = {a["alias"] for a in ra if a.get("enabled")}
        check("native TOTP and WebAuthn required actions are enabled", {"CONFIGURE_TOTP", "webauthn-register", "webauthn-register-passwordless"} <= enabled, str(sorted(enabled)))
        s, fl = f.adm(A, "GET", "acme/authentication/flows")
        check("no third-party SMS-OTP authenticator in the realm", not any(x["alias"].lower().find("sms") >= 0 for x in fl) and "otp-and-password" not in str(fl).lower())
        secret_holder = {}
        def enroll(sec): secret_holder["s"] = sec; return totp(sec)
        code, msg = drive(f.opener(), nm, pw, enroll=enroll)
        check("first login forces TOTP enrolment, accepts a valid code and completes", bool(code) and "s" in secret_holder, msg)
        s, creds = f.adm(A, "GET", f"acme/users/{uid}/credentials")
        check("an OTP credential is now stored for the user", any(c["type"] == "otp" for c in creds), str([c["type"] for c in creds]))
        code, msg = drive(f.opener(), nm, pw, otp_fn=lambda: totp(secret_holder["s"], time.time() + 30))   # next window: Keycloak rejects replay of the enrolment code
        check("later login prompts for OTP and a valid code succeeds", bool(code), msg)
        code, msg = drive(f.opener(), nm, pw, otp_fn=lambda: "000000")
        check("a wrong OTP code is rejected (no authorization code)", code is None, msg)
        code, msg = drive(f.opener(), nm, pw)
        check("password alone no longer completes login (OTP required)", code is None and "OTP" in msg, msg)
    finally:
        f.adm(A, "DELETE", f"acme/users/{uid}")
    print(f"\n{sum(R)}/{len(R)} checks passed"); return 0 if all(R) else 1
if __name__ == "__main__": sys.exit(main())
