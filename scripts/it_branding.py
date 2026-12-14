#!/usr/bin/env python3
"""Live UC-THM-04 checks: per-tenant login branding via awgment.brand.* realm attributes.

Env: KC_BASE, KC_BOOTSTRAP_ADMIN_PASSWORD, and the same AWGMENT_BRAND_ALLOWED_ORIGINS the stack was started with
(must contain at least one https origin, e.g. https://cdn.brand.test). Creates a throw-away realm `brandtest`
from realm-templates/tenant-realm.json and deletes it afterwards. Stdlib only. Exit 0 = all passed."""
import json, os, re, sys, urllib.parse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import it_federation as f

BASE, check, R = f.BASE, f.check, f.RESULTS
ORIGINS = os.environ.get("AWGMENT_BRAND_ALLOWED_ORIGINS", "").split()
if not ORIGINS: sys.exit("set AWGMENT_BRAND_ALLOWED_ORIGINS (e.g. https://cdn.brand.test) to the value the stack runs with")
OK = ORIGINS[0].rstrip("/")
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")

def page(realm):
    op = f.opener()
    url = (f"{BASE}/realms/{realm}/protocol/openid-connect/auth?client_id=awgment-web&response_type=code&scope=openid"
           f"&redirect_uri={urllib.parse.quote(f.REDIRECT)}&code_challenge=abcdefghijklmnopqrstuvwxyzabcdefghijklmnopq&code_challenge_method=S256")
    for _ in range(6):
        s, h, b = f.req(op, url)
        if s in (301, 302, 303): url = urllib.parse.urljoin(url, h.get("Location") or h.get("location")); continue
        return s, {k.lower(): v for k, v in h.items()}, b
    return 0, {}, ""

def set_brand(tok, realm, attrs):
    s, r = f.adm(tok, "GET", realm)
    r["attributes"] = {k: v for k, v in (r.get("attributes") or {}).items() if not k.startswith("awgment.brand.")}
    r["attributes"].update({"awgment.brand." + k: v for k, v in attrs.items()})
    s, _ = f.adm(tok, "PUT", realm, r); assert s == 204, s

def create_realm(tok, name):
    t = open(os.path.join(ROOT, "realm-templates", "tenant-realm.json")).read().replace("__TENANT_ID__", name)
    t = re.sub(r"\$\{([A-Z0-9_]+)(?::([^}]*))?\}", lambda m: os.environ.get(m.group(1), m.group(2) or ""), t)
    s, b = f.adm(tok, "POST", "", json.loads(t)); assert s == 201, (s, b)

def main():
    tok = f.admin_token()
    f.adm(tok, "DELETE", "brandtest"); set_brand(tok, "acme", {})
    create_realm(tok, "brandtest")
    try:
        # --- default / fallback -------------------------------------------------------------------------
        s, h, b = page("acme")
        check("unconfigured tenant renders 200", s == 200, str(s))
        check("unconfigured tenant: no brand overrides (default Awgment look)", "kc-brand-subtitle" not in b and "kc-brand-footer" not in b and "--awgment-primary-color:" not in b)
        check("unconfigured tenant: default favicon", "/img/favicon.ico" in b)
        csp = h.get("content-security-policy", "")
        check("realm CSP keeps frame/object restrictions and img-src allowlist", "object-src 'none'" in csp and f"img-src 'self' data: {' '.join(ORIGINS)}" in csp, csp)

        # --- two tenants, two looks, same image ----------------------------------------------------------
        A = {"title": "Acme Corp", "subtitle": "Sign in to Acme", "footerText": "(c) Acme 2026", "primaryColor": "#112233", "accentColor": "#aabbcc",
             "logoUrl": f"{OK}/acme/logo.svg", "faviconUrl": f"{OK}/acme/fav.ico", "backgroundUrl": "img/awgment-bg.svg", "supportUrl": "https://help.acme.example/s"}
        B = {"title": "Brand Test Ltd", "subtitle": "Welcome back", "footerText": "(c) BrandTest", "primaryColor": "#445566", "accentColor": "#ddeeff",
             "logoUrl": f"{OK}/bt/logo.png"}
        set_brand(tok, "acme", A); set_brand(tok, "brandtest", B)
        _, _, pa = page("acme"); _, _, pb = page("brandtest")
        for label, p, cfg, other in (("acme", pa, A, B), ("brandtest", pb, B, A)):
            check(f"[{label}] title, subtitle and footer rendered", all(cfg[k] in p for k in ("title", "subtitle", "footerText") if k in cfg) and cfg["title"] in re.search(r"<title>(.*?)</title>", p, re.S).group(1))
            check(f"[{label}] colors bound to CSS custom properties", f"--awgment-primary-color: {cfg['primaryColor']}" in p and f"--awgment-accent-color: {cfg['accentColor']}" in p)
            check(f"[{label}] logo url bound", f'url("{cfg["logoUrl"]}")' in p)
            check(f"[{label}] other tenant's values absent", other["title"] not in p and other["primaryColor"] not in p and other["logoUrl"] not in p)
        check("[acme] favicon + local background + support link", f'rel="icon" href="{A["faviconUrl"]}"' in pa and "/resources/" in pa and "img/awgment-bg.svg" in pa
              and f'href="{A["supportUrl"]}" target="_blank" rel="noopener noreferrer"' in pa)
        check("[brandtest] no support link, default favicon", "noopener noreferrer" not in pb and "/img/favicon.ico" in pb)
        check("local background asset is served", f.req(f.opener(), BASE + re.search(r'url\("([^"]*awgment-bg\.svg)"\)', pa).group(1).replace("&amp;", "&"))[0] == 200)

        # --- negative: every attack is rejected, page still works, defaults come back ----------------------
        attacks = {
            "primaryColor": ["#000;background:url(https://evil.example/x)", "red", "#00000", "#000000}body{display:none", "expression(alert(1))"],
            "accentColor": ["#fff", "url(javascript:alert(1))"],
            "logoUrl": ["javascript:alert(1)", "data:image/svg+xml;base64,PHN2Zz48L3N2Zz4=", "https://evil.example/x.png", f"{OK}.evil.example/x.png",
                        f"{OK}/x.png\");background:url(//evil.example", "http://" + OK.split("//")[1] + "/x.png", f"https://{OK.split('//')[1]}@evil.example/x.png"],
            "faviconUrl": ["https://evil.example/f.ico", "javascript:alert(1)"],
            "backgroundUrl": ["https://evil.example/bg.png", "img/../../etc/passwd", "data:text/html,x"],
            "supportUrl": ["javascript:alert(1)", "data:text/html,<script>alert(1)</script>", "http://insecure.example/"],
        }
        for key, vals in attacks.items():
            for v in vals:
                set_brand(tok, "brandtest", {key: v})
                s, _, p = page("brandtest")
                leaked = (f"color: {v}" in p) if key.endswith("Color") else (v in p or urllib.parse.quote(v) in p)
                check(f"rejected {key}={v[:48]!r}", s == 200 and not leaked and "evil.example" not in p and "javascript:" not in p, f"status={s} leaked={leaked}")
        # text attacks: escaped, never raw
        for payload in ("<script>alert(1)</script>", "\"><img src=x onerror=alert(1)>", "</title><script>alert(1)</script>"):
            set_brand(tok, "brandtest", {"title": payload, "subtitle": payload, "footerText": payload})
            s, _, p = page("brandtest")
            check(f"text payload escaped: {payload[:30]!r}", s == 200 and payload not in p and "&lt;" in p and "<script>alert(1)" not in p and "<img src=x" not in p)
        for key, n in (("title", 81), ("subtitle", 161), ("footerText", 161)):
            set_brand(tok, "brandtest", {key: "x" * n}); _, _, p = page("brandtest")
            check(f"over-long {key} ({n}) falls back", "x" * n not in p)
        set_brand(tok, "brandtest", {"title": "x" * 80}); _, _, p = page("brandtest")
        check("80-char title accepted (boundary)", "x" * 80 in p)

        # --- clearing restores defaults; login still functional -------------------------------------------
        set_brand(tok, "acme", {}); _, _, p = page("acme")
        check("clearing attributes restores Awgment defaults without redeploy", "kc-brand-subtitle" not in p and "Acme Corp" not in p and "--awgment-primary-color:" not in p)
        check("login form still present", 'name="username"' in p or "kc-form-login" in p or 'id="username"' in p)
    finally:
        f.adm(tok, "DELETE", "brandtest"); set_brand(tok, "acme", {})
    print(f"\n{sum(R)}/{len(R)} checks passed"); return 0 if all(R) else 1
if __name__ == "__main__": sys.exit(main())
