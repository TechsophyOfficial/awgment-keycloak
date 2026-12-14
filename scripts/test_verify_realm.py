#!/usr/bin/env python3
"""Positive + negative (mutation) tests for verify_realm.py. Run: python3 scripts/test_verify_realm.py"""
import copy, json, os, sys, unittest
sys.path.insert(0, os.path.dirname(__file__))
from verify_realm import verify
ROOT = os.path.join(os.path.dirname(__file__), "..", "realm-templates")
def load(n): return json.load(open(os.path.join(ROOT, n)))

def mut_profile(r, fn):
    p = r["components"]["org.keycloak.userprofile.UserProfileProvider"][0]["config"]
    cfg = json.loads(p["kc.user.profile.config"][0]); fn(cfg); p["kc.user.profile.config"] = [json.dumps(cfg)]
def client(r, cid): return next(c for c in r["clients"] if c["clientId"] == cid)

class T(unittest.TestCase):
    def tenant(self): return load("tenant-realm.json")
    def test_positive(self):
        self.assertEqual(verify(self.tenant(), "tenant"), []); self.assertEqual(verify(load("platform-realm.json"), "platform"), [])
    def bad(self, fn, kind="tenant", base=None):
        r = base or self.tenant(); fn(r); self.assertTrue(verify(r, kind))
    def test_token_lifespan(self): self.bad(lambda r: r.update(accessTokenLifespan=301))
    def test_platform_admin_in_tenant(self):
        self.bad(lambda r: r["roles"]["client"]["awgment-account"].append({"name": "awgment-platform-admin"}))
    def test_editable_status(self):
        self.bad(lambda r: mut_profile(r, lambda c: [a["permissions"].update(edit=["admin", "user"]) for a in c["attributes"] if a["name"] == "awgment_status"]))
    def test_unmanaged_attrs(self): self.bad(lambda r: mut_profile(r, lambda c: c.update(unmanagedAttributePolicy="ENABLED")))
    def test_missing_idp_tenant_mapper(self):
        self.bad(lambda r: client(r, "awgment-web")["protocolMappers"].__delitem__(slice(2, 3)))
    def test_missing_aud(self): self.bad(lambda r: client(r, "awgment-web")["protocolMappers"].pop(0))
    def test_wildcard_redirect(self): self.bad(lambda r: client(r, "awgment-web").update(redirectUris=["*"]))
    def test_wildcard_origin(self): self.bad(lambda r: client(r, "awgment-web").update(webOrigins=["*"]))
    def test_direct_grants(self): self.bad(lambda r: client(r, "awgment-web").update(directAccessGrantsEnabled=True))
    def test_brute_force(self): self.bad(lambda r: r.update(bruteForceProtected=False))
    def test_ssl_none(self): self.bad(lambda r: r.update(sslRequired="none"))
    def test_dup_email(self): self.bad(lambda r: r.update(duplicateEmailsAllowed=True))
    def test_account_not_bearer(self): self.bad(lambda r: client(r, "awgment-account").update(bearerOnly=False))
    def test_sync_impersonation(self):
        def f(r): next(u for u in r["users"] if u["serviceAccountClientId"] == "awgment-admin-sync")["clientRoles"]["realm-management"].append("impersonation")
        self.bad(f)
    def test_service_client_standard_flow(self): self.bad(lambda r: client(r, "awgment-service-client").update(standardFlowEnabled=True))
    def test_full_scope(self): self.bad(lambda r: client(r, 'awgment-service-client').update(fullScopeAllowed=True))
    def test_service_scope_mapping(self): self.bad(lambda r: r['clientScopeMappings']['awgment-account'].pop())
if __name__ == "__main__": unittest.main()
