#!/usr/bin/env python3
"""Phase 7 release gate (USE_CASES.md Section 8): runs the 8 acceptance scenarios against a live stack and prints a matrix.

Env: KC_BASE (public :8080), KC_MGMT_BASE (management :9000), MAILPIT_BASE, ACCEPT_CONTAINER (Keycloak container name, for the
image checks), plus the secrets used by the suites (see scripts/ci_smoke.sh, which sets everything up). Exit 0 = all 8 pass.
Keycloak-side scope only: the awgment-app-account validators (ServiceAccountPrincipalDetector, JwtAuthorizedPartyValidator,
KeycloakRealmContractVerifier) and its Phase 7 E2E suite are NOT run here."""
import os, re, subprocess, sys, urllib.request, urllib.error
S = os.path.dirname(os.path.abspath(__file__)); PY = sys.executable
MGMT = os.environ.get("KC_MGMT_BASE", "http://localhost:9000").rstrip("/"); BASE = os.environ.get("KC_BASE", "http://localhost:8080").rstrip("/")
CONTAINER = os.environ.get("ACCEPT_CONTAINER", "")

def http(url):
    try: return urllib.request.urlopen(url, timeout=10).status
    except urllib.error.HTTPError as e: return e.code
    except Exception: return 0

def image_checks():
    """Scenario 1 (container part). Returns list of (name, ok, detail)."""
    out = []
    def dx(cmd): return subprocess.run(["docker", "exec", CONTAINER, "sh", "-c", cmd], capture_output=True, text=True).stdout.strip()
    out.append(("runs as non-root uid 1000", dx("id -u") == "1000", dx("id -u")))
    for p in ("started", "ready", "live"): out.append((f"/health/{p} is 200 on :9000", http(f"{MGMT}/health/{p}") == 200, ""))
    out.append(("/metrics is served on :9000", http(f"{MGMT}/metrics") == 200, ""))
    out.append(("health and metrics are NOT served on public :8080", http(f"{BASE}/health/ready") != 200 and http(f"{BASE}/metrics") != 200, ""))
    legacy = dx("find /opt/keycloak -type f \\( -name '*.ear' -o -name '*.war' -o -name 'standalone.xml' -o -name 'standalone*.xml' \\) 2>/dev/null")
    out.append(("no .ear/.war/standalone.xml in the image", legacy == "", legacy[:200]))
    jars = sorted(dx("ls /opt/keycloak/providers 2>/dev/null | grep -i '\\.jar$'").split())
    out.append(("providers/ holds only the audited branding jar (no legacy SPI jars)", jars == ["awgment-keycloak-branding.jar"], str(jars)))
    keys = dx("grep -rIl 'BEGIN [A-Z ]*PRIVATE KEY' /opt/keycloak/providers /opt/keycloak/themes /opt/keycloak/conf 2>/dev/null")
    out.append(("no private key material in providers/themes/conf", keys == "", keys[:200]))
    return out

def run(spec):
    script, *args = spec.split()
    args = [os.path.join(S, "..", a) if a.endswith(".json") else a for a in args]
    r = subprocess.run([PY, "-W", "ignore", os.path.join(S, script), *args], capture_output=True, text=True)
    m = re.findall(r"(\d+)/(\d+) checks passed", r.stdout); fails = [l for l in r.stdout.splitlines() if l.startswith("FAIL") or l.startswith("VIOLATION")]
    if m: ok = m[-1][0] == m[-1][1] and r.returncode == 0; label = f"{m[-1][0]}/{m[-1][1]}"
    else: ok = r.returncode == 0; label = "OK" if ok else "FAIL"
    return ok, label, fails or ([] if ok else (r.stdout + r.stderr).strip().splitlines()[-3:])

SCENARIOS = [
    (1, "Immutable non-root container and probe isolation", ["IMAGE", "check_repo_hygiene.py"]),
    (2, "Realm contract verifier (positive and fail-closed negative)", ["test_verify_realm.py", "it_realm_lifecycle.py"]),
    (3, "Declarative user profile tamper resistance", ["it_users.py"]),
    (4, "Single-tenant IdP and anti-account-takeover broker flow", ["it_federation.py", "it_mfa.py"]),
    (5, "Token scoping and azp/client_id anti-spoofing", ["it_users.py", "it_realm_lifecycle.py", "it_token_exchange.py"]),
    (6, "Synchronous revocation and realm suspension", ["it_users.py", "it_realm_lifecycle.py"]),
    (7, "Localized execute-actions-email via Mailpit", ["it_themes.py"]),
    (8, "Theme CSP, per-tenant branding safety, zero-secret/zero-wildcard hygiene", ["it_themes.py", "it_branding.py", "check_theme_hygiene.py", "check_repo_hygiene.py",
                                                                                 "verify_realm.py realm-templates/tenant-realm.json --kind tenant", "verify_realm.py realm-templates/platform-realm.json --kind platform"]),
]

def main():
    cache, allok = {}, True
    if not CONTAINER: print("ACCEPT_CONTAINER not set: scenario 1 image checks cannot run"); return 2
    print("Phase 7 release gate (Keycloak-side)\n")
    for n, title, parts in SCENARIOS:
        res = []
        for p in parts:
            if p not in cache:
                if p == "IMAGE":
                    chk = image_checks(); bad = [f"FAIL {a} [{d}]" for a, ok, d in chk if not ok]
                    cache[p] = (not bad, f"{len(chk) - len(bad)}/{len(chk)}", bad)
                else: cache[p] = run(p)
            res.append((p, cache[p]))
        ok = all(r[1][0] for r in res); allok &= ok
        print(f"[{'PASS' if ok else 'FAIL'}] Scenario {n}: {title}")
        for p, (pok, label, fails) in res:
            print(f"        {'ok  ' if pok else 'FAIL'} {p.replace('IMAGE', 'image checks (docker exec + probes)'):42s} {label}")
            for l in fails[:6]: print("             " + l)
    print(f"\nRELEASE GATE: {'PASS' if allok else 'FAIL'} (Keycloak-side; app-account E2E not included)"); return 0 if allok else 1
if __name__ == "__main__": sys.exit(main())
