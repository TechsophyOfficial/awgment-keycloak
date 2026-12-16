# RFC 8693 token exchange readiness (UC-TOK-04)

## Status: supported by Keycloak 26.8.3, off for every client by default
Keycloak 26.8.3 supports **standard token exchange** (RFC 8693, internal-to-internal) since 26.2.0. It is enabled
server-wide but each client must opt in with the attribute `standard.token.exchange.enabled=true`. No client in any realm
template sets it. The legacy V1 exchange and fine-grained admin permissions V1 stay disabled (they are preview features and V1
is removed in Keycloak 27).

Verified live (`scripts/it_realm_lifecycle.py`, `scripts/it_token_exchange.py`, part of the release gate):
- an exchange request from `awgment-service-client` is refused while its attribute is not set;
- the exported realm carries no token-exchange attribute set to `true`;
- for a client that has the attribute, an exchange of a user's token returns a token with `sub` = the user, `azp` = the actor
  client, `aud=awgment-account`, **no refresh token** and a lifetime of at most 300 seconds;
- a client without the attribute and an invalid subject token are both refused.

## The `act` (actor) claim
Plain standard token exchange does **not** emit `act`; the `sub` stays the user and the actor is only visible as `azp`
(verified). The `act` claim comes from the **token exchange delegation** feature (`token-exchange-delegation`), which Keycloak
documents as *preview, not fully supported*. It needs `--features=token-exchange-delegation,parameterized-scopes`, fine-grained
admin permissions V2 with a `delegate` permission, a client with *Consent required*, and an `actor_token` on the exchange request.
It is not enabled in this image. If `awgment-app-account` (UC-ACL-06) must receive `act`, either:
1. accept the preview feature, enable it at build time in the `Dockerfile`, and add a live test of the full flow; or
2. derive the actor from `azp` (always present on an exchanged token) and keep the preview feature off. This is the current state.

## Enabling exchange for a client (checklist)
1. Enable it per client, for an explicit allowlist of confidential actor clients only (never `awgment-web`, never public
   clients): set `standard.token.exchange.enabled=true`. Keep `fullScopeAllowed=false` on the actor client.
2. The subject token must already include the actor client as audience or `azp`.
3. Add the audience mapper for `awgment-account` to the actor client so the exchanged token has `aud=awgment-account`.
4. Re-run `scripts/it_token_exchange.py` against the realm after the change.
5. Keep the exchanged-token lifetime at or below `accessTokenLifespan` (300 s) and never return refresh tokens on exchange.
