#!/usr/bin/env python3
"""Render an IdP template to JSON (stdout) for the admin API or a realm import.

  render_idp.py entra  <alias> <entra-tenant-guid> [display name]
  render_idp.py google <alias> <hosted-domain>     [display name]

Client id/secret are ${ALIAS_CLIENT_ID} / ${ALIAS_CLIENT_SECRET} placeholders
(alias upper-cased, '-' -> '_'); nothing secret is written. One call per Entra tenant:
never use /common, /organizations or /consumers.
"""
import json, os, re, sys
HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "realm-templates", "idp")

def render(kind, alias, value, display=None):
    if not re.fullmatch(r"[a-z][a-z0-9-]{1,48}", alias): raise SystemExit("invalid alias")
    if kind == "entra":
        if not re.fullmatch(r"[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}", value): raise SystemExit("entra tenant must be a GUID (not common/organizations/consumers)")
        tpl, subs = "entra-oidc.idp.json", {"__ENTRA_TID__": value}
    elif kind == "google":
        if not re.fullmatch(r"([a-z0-9-]+\.)+[a-z]{2,}", value): raise SystemExit("hosted domain must be a concrete domain")
        tpl, subs = "google-workspace.idp.json", {"__HOSTED_DOMAIN__": value}
    else: raise SystemExit("kind must be entra or google")
    s = open(os.path.join(HERE, tpl)).read()
    subs.update({"__IDP_ALIAS__": alias, "__ENV_PREFIX__": alias.upper().replace("-", "_"), "__DISPLAY_NAME__": display or alias})
    for k, v in subs.items(): s = s.replace(k, v)
    return json.loads(s)

if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) < 3: print(__doc__); sys.exit(2)
    print(json.dumps(render(a[0], a[1], a[2], a[3] if len(a) > 3 else None), indent=2))
