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
It is not enabled in this image, and we do not depend on it.

### How a service client acts for a user without `act` (chosen design)
An exchanged token is issued to the calling client, so `azp` names the actor. `azp` alone cannot tell an exchanged token from
a normal login through the same client (checked on 26.8.3: the two tokens differ only in the undocumented `jti` prefix, which
we do not rely on). The safe marker is configuration: make the actor an **exchange-only client**, with
`standard.token.exchange.enabled=true` and every login flow off (`standardFlowEnabled`, `implicitFlowEnabled`,
`directAccessGrantsEnabled` all `false`). Such a client can only ever hold a user's token through exchange.

`awgment-app-account` lists these clients in `AWGMENT_ACL_DELEGATION_EXCHANGE_ACTOR_CLIENTS` and, for a token with no `act`
claim whose `azp` is on that list, treats `azp` as the actor. A token that does carry `act` is judged by the `act` rules only.
`scripts/it_token_exchange.py` proves both halves: the exchange-only client still gets an exchanged token (`sub` = user,
`azp` = the client, no `act`, no refresh token) and cannot log a person in directly.
Never put a client on that list if it can log a person in; the app cannot see the client's flags.

## Enabling exchange for a client (checklist)
1. Enable it per client, for an explicit allowlist of confidential actor clients only (never `awgment-web`, never public
   clients): set `standard.token.exchange.enabled=true`. Keep `fullScopeAllowed=false` on the actor client.
2. The subject token must already include the actor client as audience or `azp`. For an exchange-only actor, also turn off its
   standard, implicit and direct-grant flows (see above).
3. Add the audience mapper for `awgment-account` to the actor client so the exchanged token has `aud=awgment-account`.
4. Re-run `scripts/it_token_exchange.py` against the realm after the change.
5. Keep the exchanged-token lifetime at or below `accessTokenLifespan` (300 s) and never return refresh tokens on exchange.
