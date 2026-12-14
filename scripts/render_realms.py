#!/usr/bin/env python3
import copy, json, os, re, sys
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
T, OUT = os.path.join(ROOT, "realm-templates"), os.path.join(ROOT, "realms")
load = lambda *p: json.load(open(os.path.join(T, *p)))
def dump(name, obj):
    with open(os.path.join(OUT, name), "w") as f: json.dump(obj, f, indent=2); f.write("\n")

tenants = sys.argv[1:] or ["acme"]
os.makedirs(OUT, exist_ok=True)
dump("platform-realm.json", load("platform-realm.json"))
mock_a = load("mock-entra-realm.json"); dump("mock-entra-realm.json", mock_a)
# Second mock Entra tenant: different tid, SAME user email (for the cross-IdP collision test)
mock_b = copy.deepcopy(mock_a)
mock_b["realm"] = "mock-entra-b"; mock_b["displayName"] = "Mock Entra ID B (LOCAL DEV ONLY)"
c = mock_b["clients"][0]
c["redirectUris"] = [c["redirectUris"][0].replace("/mock-entra/", "/mock-entra-b/").replace("${MOCK_ENTRA_BROKER_REDIRECT_URI:", "${MOCK_ENTRA_B_BROKER_REDIRECT_URI:")]
c["protocolMappers"][0]["config"]["claim.value"] = "${MOCK_ENTRA_B_TID:22222222-2222-2222-2222-222222222222}"
dump("mock-entra-b-realm.json", mock_b)

mock_idp = open(os.path.join(T, "idp", "mock-entra.idp.json")).read()
for t in tenants:
    if not re.fullmatch(r"[a-z][a-z0-9_]{1,49}", t): sys.exit(f"invalid tenantId: {t}")
    r = json.loads(json.dumps(load("tenant-realm.json")).replace("__TENANT_ID__", t))
    for alias, realm, tid in (("mock-entra", "mock-entra", "${MOCK_ENTRA_TID:11111111-1111-1111-1111-111111111111}"),
                              ("mock-entra-b", "mock-entra-b", "${MOCK_ENTRA_B_TID:22222222-2222-2222-2222-222222222222}")):
        frag = json.loads(mock_idp.replace("__IDP_ALIAS__", alias).replace("__MOCK_REALM__", realm).replace("__DISPLAY_NAME__", alias).replace("__TID__", tid))
        r["identityProviders"] += frag["identityProviders"]; r["identityProviderMappers"] += frag["identityProviderMappers"]
    dump(f"{t}-realm.json", r)
print("rendered: platform mock-entra mock-entra-b " + " ".join(tenants))
