#!/usr/bin/env python3
import copy, json, os, re, sys
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
T, OUT = os.path.join(ROOT, "realm-templates"), os.path.join(ROOT, "realms")
load = lambda *p: json.load(open(os.path.join(T, *p)))
def dump(name, obj):
    with open(os.path.join(OUT, name), "w") as f: json.dump(obj, f, indent=2); f.write("\n")

# "name" -> tenant realm with both mock Entra IdPs (federation tests);
# "name:office365" -> one mock Entra IdP aliased "office365" ("Office365 Login"), as an app like PPM sees it.
specs = [tuple(a.partition(":")[::2]) for a in (sys.argv[1:] or ["acme", "techsophy:office365", "globex:office365"])]
for n, mode in specs:
    if mode not in ("", "office365"): sys.exit(f"unknown tenant mode: {n}:{mode}")
tenants = [n for n, _ in specs]
os.makedirs(OUT, exist_ok=True)
dump("platform-realm.json", load("platform-realm.json"))
mock_a = load("mock-entra-realm.json")
# Every office365-mode tenant brokers to mock-entra too: allow its broker endpoint as a redirect URI.
mock_a["clients"][0]["redirectUris"] += [f"${{KC_DEV_BASE_URL:http://localhost:8080}}/realms/{n}/broker/office365/endpoint"
                                         for n, mode in specs if mode == "office365"]
dump("mock-entra-realm.json", mock_a)
# Second mock Entra tenant: different tid, SAME user email (for the cross-IdP collision test)
mock_b = copy.deepcopy(mock_a)
mock_b["realm"] = "mock-entra-b"; mock_b["displayName"] = "Mock Entra ID B (LOCAL DEV ONLY)"
c = mock_b["clients"][0]
c["redirectUris"] = [c["redirectUris"][0].replace("/mock-entra/", "/mock-entra-b/").replace("${MOCK_ENTRA_BROKER_REDIRECT_URI:", "${MOCK_ENTRA_B_BROKER_REDIRECT_URI:")]
c["protocolMappers"][0]["config"]["claim.value"] = "${MOCK_ENTRA_B_TID:22222222-2222-2222-2222-222222222222}"
dump("mock-entra-b-realm.json", mock_b)

mock_idp = open(os.path.join(T, "idp", "mock-entra.idp.json")).read()
for t, mode in specs:
    if not re.fullmatch(r"[a-z][a-z0-9_]{1,49}", t): sys.exit(f"invalid tenantId: {t}")
    r = json.loads(json.dumps(load("tenant-realm.json")).replace("__TENANT_ID__", t))
    idps = ((("office365", "mock-entra", "${MOCK_ENTRA_TID:11111111-1111-1111-1111-111111111111}", "Office365 Login"),) if mode == "office365" else
            (("mock-entra", "mock-entra", "${MOCK_ENTRA_TID:11111111-1111-1111-1111-111111111111}", "mock-entra"),
             ("mock-entra-b", "mock-entra-b", "${MOCK_ENTRA_B_TID:22222222-2222-2222-2222-222222222222}", "mock-entra-b")))
    for alias, realm, tid, display in idps:
        frag = json.loads(mock_idp.replace("__IDP_ALIAS__", alias).replace("__MOCK_REALM__", realm).replace("__DISPLAY_NAME__", display).replace("__TID__", tid))
        r["identityProviders"] += frag["identityProviders"]; r["identityProviderMappers"] += frag["identityProviderMappers"]
    if mode == "office365":
        # app-facing companies are English-only: one supported locale, so the login page shows no language picker
        r["supportedLocales"], r["defaultLocale"] = ["en"], "en"
    dump(f"{t}-realm.json", r)
print("rendered: platform mock-entra mock-entra-b " + " ".join(tenants))
