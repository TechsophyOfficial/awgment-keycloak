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
        self.bad(lambda r: client(r, "awgment-web").update(protocolMappers=[m for m in client(r, "awgment-web")["protocolMappers"] if not m["name"].startswith("idp_tenant_id")]))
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
    # --- techsophy PPM clients
    def test_ppm_web_direct_grants(self): self.bad(lambda r: client(r, "ppm-web").update(directAccessGrantsEnabled=True))
    def test_ppm_web_no_pkce(self): self.bad(lambda r: client(r, "ppm-web").update(attributes={}))
    def test_ppm_web_full_scope(self): self.bad(lambda r: client(r, "ppm-web").update(fullScopeAllowed=True))
    def test_ppm_web_no_audience(self): self.bad(lambda r: client(r, "ppm-web").update(protocolMappers=[]))
    def test_ppm_web_wildcard_redirect(self): self.bad(lambda r: client(r, "ppm-web").update(redirectUris=["*"]))
    def test_ppm_sync_extra_role(self):
        def f(r): next(u for u in r["users"] if u["serviceAccountClientId"] == "ppm-admin-sync")["clientRoles"]["realm-management"].append("manage-realm")
        self.bad(f)
    def test_ppm_sync_standard_flow(self): self.bad(lambda r: client(r, "ppm-admin-sync").update(standardFlowEnabled=True))
    # --- identity providers / broker flow
    def with_idps(self, *specs):
        import render_idp
        r = self.tenant()
        for kind, alias, val in specs:
            f = render_idp.render(kind, alias, val); r["identityProviders"] += f["identityProviders"]; r["identityProviderMappers"] += f["identityProviderMappers"]
        return r
    def idp(self, r, alias): return next(i for i in r["identityProviders"] if i["alias"] == alias)
    A, B = "11111111-aaaa-bbbb-cccc-111111111111", "22222222-aaaa-bbbb-cccc-222222222222"
    def test_multi_entra_positive(self): self.assertEqual(verify(self.with_idps(("entra", "entra-corp-a", self.A), ("entra", "entra-corp-b", self.B), ("google", "google-ws", "corp.example.com")), "tenant"), [])
    def test_idp_common_issuer(self):
        r = self.with_idps(("entra", "ent", self.A)); self.idp(r, "ent")["config"]["issuer"] = "https://login.microsoftonline.com/common/v2.0"; self.assertTrue(verify(r, "tenant"))
    def test_idp_organizations_endpoint(self):
        r = self.with_idps(("entra", "ent", self.A)); self.idp(r, "ent")["config"]["jwksUrl"] = "https://login.microsoftonline.com/organizations/discovery/v2.0/keys"; self.assertTrue(verify(r, "tenant"))
    def test_idp_google_wildcard(self):
        r = self.with_idps(("google", "goo", "corp.example.com")); self.idp(r, "goo")["config"]["hostedDomain"] = "*"; self.assertTrue(verify(r, "tenant"))
    def test_idp_no_signature_validation(self):
        r = self.with_idps(("entra", "ent", self.A)); self.idp(r, "ent")["config"]["validateSignature"] = "false"; self.assertTrue(verify(r, "tenant"))
    def test_idp_sync_import(self):
        r = self.with_idps(("entra", "ent", self.A)); self.idp(r, "ent")["config"]["syncMode"] = "IMPORT"; self.assertTrue(verify(r, "tenant"))
    def test_idp_wrong_flow(self):
        r = self.with_idps(("entra", "ent", self.A)); self.idp(r, "ent")["firstBrokerLoginFlowAlias"] = "first broker login"; self.assertTrue(verify(r, "tenant"))
    def test_idp_missing_mapper(self):
        r = self.with_idps(("entra", "ent", self.A)); r["identityProviderMappers"] = []; self.assertTrue(verify(r, "tenant"))
    def test_idp_not_allowlisted(self):
        r = self.with_idps(("entra", "ent", self.A)); self.idp(r, "ent")["providerId"] = "github"; self.assertTrue(verify(r, "tenant"))
    def test_flow_with_auto_link(self):
        def f(r): next(x for x in r["authenticationFlows"] if x["alias"] == "first-broker-login-no-email-link")["authenticationExecutions"].append({"authenticator": "idp-auto-link", "requirement": "REQUIRED"})
        self.bad(f)
    def test_flow_missing(self): self.bad(lambda r: r.update(authenticationFlows=[x for x in r["authenticationFlows"] if x["alias"] != "first-broker-login-no-email-link"]))
    def test_missing_basic_scope(self): self.bad(lambda r: client(r, "awgment-web")["defaultClientScopes"].remove("basic"))
    # --- live (partial-export of a running realm) mode ---
    def live_export(self):
        r = self.tenant()
        r["roles"]["client"]["realm-management"] = [{"name": "realm-admin", "composite": True}]
        r["roles"]["realm"] = [{"name": "offline_access"}, {"name": "uma_authorization"}, {"name": "default-roles-acme"}]
        return r
    def test_live_ignores_keycloak_builtin_roles(self):
        r = self.live_export(); r["realm"] = "acme"
        self.assertTrue(verify(r, "tenant"))                         # strict static mode flags them
        self.assertEqual(verify(r, "tenant", live=True), [])         # live mode ignores built-ins
    def test_live_still_flags_custom_realm_role_and_composite_awgment_role(self):
        r = self.live_export(); r["realm"] = "acme"; r["roles"]["realm"].append({"name": "sneaky"})
        self.assertTrue(any("custom realm roles" in x for x in verify(r, "tenant", live=True)))
        r = self.live_export(); r["realm"] = "acme"; r["roles"]["client"]["awgment-account"][0]["composite"] = True
        self.assertTrue(any("must not be composite" in x for x in verify(r, "tenant", live=True)))
    def test_live_detects_drift(self):
        r = self.live_export(); r["realm"] = "acme"; r["bruteForceProtected"] = False
        self.assertTrue(any("bruteForce" in x for x in verify(r, "tenant", live=True)))
    def test_render_idp_rejects_common(self):
        import render_idp
        for bad in ("common", "organizations", "consumers", "*"):
            with self.assertRaises(SystemExit): render_idp.render("entra", "ent", bad)
        with self.assertRaises(SystemExit): render_idp.render("google", "goo", "*")
if __name__ == "__main__": unittest.main()
