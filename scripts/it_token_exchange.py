#!/usr/bin/env python3
"""Live RFC 8693 standard token exchange checks (UC-TOK-04) against a running stack (see ci_smoke.sh).

Standard token exchange is supported by Keycloak 26.2+ but is off for every client until its attribute is set. This test
creates a throwaway confidential client with the attribute on, exchanges a user's token and asserts the exchanged token:
keeps the user as `sub`, is issued to the actor client (`azp`), carries `aud=awgment-account`, has no refresh token and does
not outlive accessTokenLifespan. It also asserts that a client WITHOUT the attribute is refused, and that the `act` claim is
NOT emitted by plain exchange (it needs the preview delegation feature, which this image does not enable).
Env: KC_BASE, KC_BOOTSTRAP_ADMIN_PASSWORD. Stdlib only. The throwaway client and user are removed at the end."""
import json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import it_federation as f

BASE, check, R = f.BASE, f.check, f.RESULTS
TOK = f"{BASE}/realms/acme/protocol/openid-connect/token"
GRANT = "urn:ietf:params:oauth:grant-type:token-exchange"
AT = "urn:ietf:params:oauth:token-type:access_token"

def token(data):
    s, _, b = f.req(f.opener(), TOK, data)
    return s, (json.loads(b) if b.startswith("{") else {})

def client_rep(cid, secret, exchange):
    return {"clientId": cid, "enabled": True, "publicClient": False, "secret": secret, "directAccessGrantsEnabled": True,
            "standardFlowEnabled": False, "serviceAccountsEnabled": False, "fullScopeAllowed": False,
            "attributes": {"standard.token.exchange.enabled": "true" if exchange else "false"},
            "protocolMappers": [{"name": "aud-awgment-account", "protocol": "openid-connect", "protocolMapper": "oidc-audience-mapper",
                                 "config": {"included.client.audience": "awgment-account", "access.token.claim": "true", "id.token.claim": "false"}}]}

def xonly_rep(cid, secret):
    """An exchange-only actor: standard exchange on, every login flow off (see docs/TOKEN_EXCHANGE.md)."""
    rep = client_rep(cid, secret, True)
    rep.update({"directAccessGrantsEnabled": False, "standardFlowEnabled": False, "implicitFlowEnabled": False})
    return rep

def web_rep(cid, secret, audience):
    rep = client_rep(cid, secret, False)
    rep["protocolMappers"] = [{"name": "aud-xonly", "protocol": "openid-connect", "protocolMapper": "oidc-audience-mapper",
                               "config": {"included.client.audience": audience, "access.token.claim": "true", "id.token.claim": "false"}}]
    return rep

def main():
    A = f.admin_token(); secret = "tx-" + str(int(time.time())); pw = "Tx-Pass-1!" + secret
    made_clients, user_id = [], None
    try:
        for cid, rep in (("it-tx-actor", client_rep("it-tx-actor", secret, True)), ("it-tx-noexchange", client_rep("it-tx-noexchange", secret, False)),
                         ("it-tx-xonly", xonly_rep("it-tx-xonly", secret)), ("it-tx-web", web_rep("it-tx-web", secret, "it-tx-xonly"))):
            s, _ = f.adm(A, "POST", "acme/clients", rep); assert s == 201, (cid, s)
            made_clients.append(cid)
        s, _ = f.adm(A, "POST", "acme/users", {"username": "it-tx-user", "email": "it-tx@acme.test", "emailVerified": True, "enabled": True,
              "firstName": "Tx", "lastName": "User", "attributes": {"awgment_status": ["ACTIVE"], "userId": ["424242"], "awgment_sync_version": ["1"]},
              "credentials": [{"type": "password", "value": pw, "temporary": False}]}); assert s == 201, s
        s, u = f.adm(A, "GET", "acme/users?username=it-tx-user&exact=true"); user_id = u[0]["id"]

        def subject(cid):
            s, t = token({"grant_type": "password", "client_id": cid, "client_secret": secret, "username": "it-tx-user", "password": pw})
            return t.get("access_token") if s == 200 else None
        def exchange(cid, subj, **extra):
            return token({"grant_type": GRANT, "client_id": cid, "client_secret": secret, "subject_token": subj, "subject_token_type": AT,
                          "requested_token_type": AT, **extra})

        subj = subject("it-tx-actor"); check("subject token for the actor client is issued", bool(subj))
        s, x = exchange("it-tx-actor", subj, audience="awgment-account")
        check("exchange is allowed for a client with the attribute set", s == 200 and "access_token" in x, f"{s} {str(x)[:120]}")
        if s == 200:
            c, sc = f.jwt(x["access_token"]), f.jwt(subj)
            check("exchanged token keeps the user as sub", c.get("sub") == user_id == sc.get("sub"), str(c.get("sub")))
            check("exchanged token is issued to the actor client (azp)", c.get("azp") == "it-tx-actor", str(c.get("azp")))
            aud = c.get("aud"); aud = aud if isinstance(aud, list) else [aud]
            check("exchanged token has aud=awgment-account", "awgment-account" in aud, str(aud))
            check("no refresh token is returned on exchange", "refresh_token" not in x)
            check("exchanged token lifetime <= 300s", int(c["exp"]) - int(c["iat"]) <= 300, str(int(c["exp"]) - int(c["iat"])))
            check("plain exchange does NOT emit an act claim (delegation is a preview feature, not enabled)", "act" not in c, str(c.get("act")))
        # Exchange-only actor: how a service client can act for a user without the preview `act` claim. The app trusts
        # azp as the actor, which is only safe if the client cannot log a person in itself.
        s, xo = token({"grant_type": "password", "client_id": "it-tx-xonly", "client_secret": secret, "username": "it-tx-user", "password": pw})
        check("exchange-only actor cannot log a person in directly (no password grant)", s >= 400 and "access_token" not in xo, f"{s} {str(xo)[:100]}")
        web = subject("it-tx-web"); check("subject token for the browser-style client is issued", bool(web))
        s, xt = exchange("it-tx-xonly", web) if web else (0, {})
        check("exchange-only actor still receives an exchanged token", s == 200 and "access_token" in xt, f"{s} {str(xt)[:120]}")
        if s == 200:
            c = f.jwt(xt["access_token"])
            check("exchange-only token keeps the user as sub", c.get("sub") == user_id, str(c.get("sub")))
            check("exchange-only token names the actor in azp", c.get("azp") == "it-tx-xonly", str(c.get("azp")))
            check("exchange-only token has no act claim and no refresh token", "act" not in c and "refresh_token" not in xt)
        # the actor token must not be exchangeable by a client that was not enabled
        subj2 = subject("it-tx-noexchange")
        s2, x2 = exchange("it-tx-noexchange", subj2, audience="awgment-account") if subj2 else (0, {})
        check("exchange is refused for a client without the attribute", s2 >= 400 and "access_token" not in x2, f"{s2} {str(x2)[:100]}")
        # a service account of a different realm cannot be tricked: exchange of a garbage token fails
        s3, x3 = exchange("it-tx-actor", "not-a-token", audience="awgment-account")
        check("exchange of an invalid subject token is refused", s3 >= 400 and "access_token" not in x3, str(s3))
    finally:
        for cid in made_clients:
            s, cl = f.adm(A, "GET", f"acme/clients?clientId={cid}")
            if s == 200 and cl: f.adm(A, "DELETE", f"acme/clients/{cl[0]['id']}")
        if user_id: f.adm(A, "DELETE", f"acme/users/{user_id}")
    print(f"\n{sum(R)}/{len(R)} checks passed"); return 0 if all(R) else 1
if __name__ == "__main__": sys.exit(main())
