# Image vulnerability scan (UC-KCIMG-04)

CI runs Trivy on the built image (CRITICAL/HIGH, fixable only) and prints the report on every PR. The blocking gate
(`fail on fixable CRITICAL`) is enabled by setting the repository variable `TRIVY_BLOCK_CRITICAL=true`.

## Current baseline (Trivy, 2026-12-16, `awgment-keycloak` on `keycloak:26.8.3`)

| Severity (fixable only) | 26.0.5 image (previous) | 26.8.3 image (current) |
| --- | --- | --- |
| CRITICAL | 9 | **0** |
| HIGH | 107 | **0** |
| MEDIUM | 247 | 1 |

Both images were scanned with the same scanner and options (`trivy image --scanners vuln --ignore-unfixed`). The previous
CRITICAL findings were `keycloak-services` (CVE-2026-18963, unauthenticated account takeover), BouncyCastle, Netty,
FreeMarker and stale OS packages; all are resolved by the 26.8.3 base image. The one remaining MEDIUM finding is
`io.opentelemetry:opentelemetry-api` 1.62.0 (fixed in 1.67.0), bundled with Keycloak and not a blocker.

## Policy
- Keep the blocking gate on (`TRIVY_BLOCK_CRITICAL=true`) so any new fixable CRITICAL finding fails the build.
- Re-run this scan, and rebuild on the newest 26.8.x patch, whenever Keycloak publishes a security release. The version
  decision and upgrade notes are in [KEYCLOAK_VERSION.md](KEYCLOAK_VERSION.md).
