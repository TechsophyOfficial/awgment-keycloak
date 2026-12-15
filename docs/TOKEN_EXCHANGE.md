# RFC 8693 token exchange readiness (UC-TOK-04)

## Status: disabled by default, deliberately
Keycloak 26.0.5 ships only the **legacy token exchange (V1)**, a *preview* feature (`--features=token-exchange`) that also
needs fine-grained admin permissions (`admin-fine-grained-authz`, also preview). Neither is enabled in this image
(`kc.sh build` options in the `Dockerfile`) or in any realm template. Standard token exchange (V2, per-client
`standard.token.exchange.enabled`) arrives in later 26.x releases; it is not available in 26.0.5.

Verified (`scripts/it_realm_lifecycle.py`):
- server `disabledFeatures` contains `TOKEN_EXCHANGE` and `ADMIN_FINE_GRAINED_AUTHZ`;
- an RFC 8693 exchange request from `awgment-service-client` is refused;
- no client in the exported realm carries a token-exchange attribute set to `true`.

## Enabling it later (checklist, NOT done here)
1. Decide the Keycloak version: V1 on 26.0.5 (preview, not recommended for production) or upgrade to a release with V2.
2. Add the feature at **build** time in the `Dockerfile`, never at runtime, and review the SPI/feature warnings.
3. Enable exchange per client for an explicit allowlist of confidential actor clients only (`awgment-service-client` style;
   never `awgment-web`, never public clients). Keep `fullScopeAllowed=false` on the actor client.
4. Required claims on the exchanged token, to be asserted by a new live test before enabling anywhere:
   `aud=awgment-account`, `azp` = the actor client, `awgment_status`, `userId`, `sub` = the subject, and the `act` actor claim
   that `awgment-app-account` (UC-ACL-06) expects.
5. Not validated yet: whether the chosen Keycloak version emits `act` for delegation or only changes `sub`/`azp`.
   If it does not, UC-ACL-06 must derive the actor from `azp`, or the claim must be added with a protocol mapper. This is
   the open item that keeps #57 open.
6. Keep exchanged-token lifetime <= `accessTokenLifespan` (300s) and refuse refresh tokens on exchange.
