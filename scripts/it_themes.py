#!/usr/bin/env python3
"""Live theme + email checks against a running dev stack (docker compose up).

Env: KC_BASE (default http://localhost:8080), MAILPIT_BASE (default http://localhost:8025),
     KC_BOOTSTRAP_ADMIN_PASSWORD, AWGMENT_ADMIN_SYNC_SECRET. Stdlib only. Exit 0 = all passed.
Covers UC-THM-01 (CSP-safe login page), UC-THM-02 (email theme) and UC-LIFE-03 (localized action emails).
"""
import json, os, re, sys, time, urllib.parse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import it_federation as f

BASE, MAIL = f.BASE, os.environ.get("MAILPIT_BASE", "http://localhost:8025").rstrip("/")
R = f.RESULTS
check = f.check

def get(op, url): return f.req(op, url)
def follow(op, url, hops=10):
    for _ in range(hops):
        s, h, b = get(op, url)
        if s in (301, 302, 303, 307): url = urllib.parse.urljoin(url, h.get("Location") or h.get("location")); continue
        return s, b, url
    return 0, "", url

def proceed(op, url, form_data=None, hops=6):
    """Walk an action-token link: follow redirects and 'Click here to proceed' interstitials; submit the first
    form found (with form_data). Returns (last_status, last_body, submitted)."""
    submitted = False
    for _ in range(hops):
        s, body, url = follow(op, url)
        fm = re.search(r'<form[^>]*action="([^"]+)"', body)
        if fm and form_data is not None and not submitted and "password-new" in body:
            s, h, b = f.req(op, urllib.parse.urljoin(url, fm.group(1).replace("&amp;", "&")), form_data); submitted = True
            if s in (301, 302, 303, 307): url = urllib.parse.urljoin(url, h.get("Location") or h.get("location")); continue
            return s, b, submitted
        a = re.search(r'<a[^>]+href="([^"]*login-actions/[^"]+)"', body)
        if a: url = urllib.parse.urljoin(url, a.group(1).replace("&amp;", "&")); continue
        return s, body, submitted
    return s, body, submitted

def login_page_checks():
    op = f.opener()
    url = f"{BASE}/realms/acme/protocol/openid-connect/auth?client_id=awgment-web&response_type=code&scope=openid&redirect_uri={f.REDIRECT}&code_challenge=abcdefghijklmnopqrstuvwxyzabcdefghijklmnopq&code_challenge_method=S256"
    s, body, final = follow(op, url)
    check("login page renders (200)", s == 200, str(s))
    check("login page uses the awgment theme stylesheet", "/css/awgment.css" in body)
    refs = set(re.findall(r'(?:href|src)="([^"#][^"]*)"', body))
    resolved = {urllib.parse.urljoin(final, r.replace("&amp;", "&")) for r in refs}
    # follow stylesheet url() references (logo/background) too
    for u in [u for u in resolved if u.endswith("awgment.css")]:
        s2, _, css = get(op, u)
        resolved |= {urllib.parse.urljoin(u, x) for x in re.findall(r'url\("?([^")]+)"?\)', css)}
    ext = sorted(u for u in resolved if urllib.parse.urlparse(u).netloc != urllib.parse.urlparse(BASE).netloc and u.startswith("http"))
    check("zero external network requests (no CDN, fonts, Cloudinary)", not ext, str(ext[:5]))
    bad = []
    for u in sorted(resolved):
        if u.startswith(BASE) and "/login-actions/" not in u and "/protocol/" not in u and "/broker/" not in u and "/resources/" in u:
            if get(op, u)[0] != 200: bad.append(u)
    check(f"zero 404s across {len([u for u in resolved if '/resources/' in u])} theme resources", not bad, str(bad[:5]))
    check("zero inline event handlers (onclick=, onload=, ...)", not re.search(r'\son[a-z]+\s*=', body, re.I))
    legacy = [w for w in ("jquery", "cloudinary", "googleapis", "zocial", "Send OTP", "Enter Password", "Camunda", "FormIO", "Workflow Modeler") if w.lower() in body.lower()]
    check("no legacy assets/copy (jQuery, Cloudinary, Zocial, Send OTP, modeler marketing)", not legacy, str(legacy))
    check("enterprise IdP buttons render (mock-entra, mock-entra-b)", "broker/mock-entra/login" in body and "broker/mock-entra-b/login" in body)
    check("locale switcher offers fr and ja", "kc_locale=fr" in body and "kc_locale=ja" in body)
    m = re.search(r'href="([^"]*reset-credentials[^"]*)"', body)
    check("forgot-password link present and page renders", bool(m) and follow(op, urllib.parse.urljoin(final, m.group(1).replace("&amp;", "&")))[0] == 200)
    s, h, _ = get(op, final)
    check("CSP header present (frame/object restrictions)", "content-security-policy" in {k.lower() for k in h})

def mail_clear():
    f.req(f.opener(), f"{MAIL}/api/v1/messages", method="DELETE")
def mail_list():
    s, _, b = f.req(f.opener(), f"{MAIL}/api/v1/messages"); return json.loads(b).get("messages", [])
def mail_get(i):
    s, _, b = f.req(f.opener(), f"{MAIL}/api/v1/message/{i}"); return json.loads(b)
def wait_mail(to, tries=20):
    for _ in range(tries):
        for m in mail_list():
            if any(t["Address"] == to for t in m["To"]): return mail_get(m["ID"])
        time.sleep(1)
    return None

def email_checks():
    S = json.loads(f.req(f.opener(), f"{BASE}/realms/acme/protocol/openid-connect/token",
        {"grant_type": "client_credentials", "client_id": "awgment-admin-sync", "client_secret": os.environ["AWGMENT_ADMIN_SYNC_SECRET"]})[2])["access_token"]
    A = f.admin_token()
    cases = {"en": "Update Your Account", "fr": "Mettre à jour votre compte", "ja": "アカウントの更新"}
    foot = {"en": "This message was sent by Awgment", "fr": "Ce message a été envoyé par Awgment", "ja": "このメールはAwgmentから送信されました"}
    links = {}
    for loc, subject in cases.items():
        email = f"theme-{loc}@acme.test"
        for u in f.adm(S, "GET", f"acme/users?email={email}&exact=true")[1]: f.adm(S, "DELETE", f"acme/users/{u['id']}")
        s, _ = f.adm(S, "POST", "acme/users", {"username": f"theme-{loc}", "email": email, "emailVerified": False, "enabled": True,
            "firstName": "T", "lastName": loc, "attributes": {"locale": [loc]}})
        uid = f.adm(S, "GET", f"acme/users?username=theme-{loc}&exact=true")[1][0]["id"]
        mail_clear()
        s, r = f.adm(S, "PUT", f"acme/users/{uid}/execute-actions-email?client_id=awgment-web&redirect_uri={urllib.parse.quote(f.REDIRECT)}&lifespan=600", ["UPDATE_PASSWORD"])
        m = wait_mail(email)
        check(f"[{loc}] execute-actions-email delivered to Mailpit", s == 204 and m is not None, f"{s} {r}")
        if not m: continue
        check(f"[{loc}] subject localized: {subject}", m["Subject"] == subject, m["Subject"])
        html, text = m.get("HTML", ""), m.get("Text", "")
        check(f"[{loc}] HTML and plain-text parts both present", bool(html.strip()) and bool(text.strip()))
        check(f"[{loc}] localized awgment footer in HTML and text", foot[loc] in html and foot[loc] in text)
        urls = set(re.findall(r'https?://[^\s"\'<>)]+', html + " " + text))
        ext = sorted(u for u in urls if not u.startswith(BASE))
        check(f"[{loc}] zero external URLs (fonts/images/scripts); only Keycloak action link", not ext, str(ext[:3]))
        check(f"[{loc}] no plaintext password in message", not re.search(r'password\s*[:=]\s*\S+', text, re.I))
        mm = re.search(r'href="([^"]+action-token[^"]+)"', html)
        links[loc] = (uid, (mm.group(1).replace("&amp;", "&") if mm else None))
        check(f"[{loc}] clickable action link present", bool(links[loc][1]))
    # Complete UPDATE_PASSWORD via the emailed link (fr user)
    uid, link = links.get("fr", (None, None))
    if link:
        op = f.opener()
        s, body, done = proceed(op, link, {"password-new": "Fresh-pass-456!", "password-confirm": "Fresh-pass-456!"})
        creds = f.adm(S, "GET", f"acme/users/{uid}/credentials")[1]
        check("UPDATE_PASSWORD link completes the flow (password credential created)", done and any(c["type"] == "password" for c in creds), f"{s} {creds}")
        ra = f.adm(S, "GET", f"acme/users/{uid}")[1].get("requiredActions", [])
        check("required action cleared after completion", "UPDATE_PASSWORD" not in ra, str(ra))
    # VERIFY_EMAIL (ja user)
    uid, _ = links.get("ja", (None, None))
    if uid:
        mail_clear()
        s, _ = f.adm(S, "PUT", f"acme/users/{uid}/execute-actions-email?client_id=awgment-web&redirect_uri={urllib.parse.quote(f.REDIRECT)}", ["VERIFY_EMAIL"])
        m = wait_mail("theme-ja@acme.test")
        mm = re.search(r'href="([^"]+action-token[^"]+)"', (m or {}).get("HTML", ""))
        check("[ja] VERIFY_EMAIL email delivered with action link", bool(mm))
        if mm:
            proceed(f.opener(), mm.group(1).replace("&amp;", "&"))
            check("VERIFY_EMAIL link marks the email verified", f.adm(S, "GET", f"acme/users/{uid}")[1].get("emailVerified") is True)

def main():
    login_page_checks(); email_checks()
    print(f"\n{sum(R)}/{len(R)} checks passed"); return 0 if all(R) else 1
if __name__ == "__main__": sys.exit(main())
