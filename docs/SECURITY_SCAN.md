# Image vulnerability scan (UC-KCIMG-04)

CI runs Trivy on the built image (CRITICAL/HIGH, fixable only) and prints the report on every PR. The blocking gate
(`fail on fixable CRITICAL`) is enabled by setting the repository variable `TRIVY_BLOCK_CRITICAL=true`.

## Current baseline (Trivy 0.58, 2026-12-15, `awgment-keycloak` on `keycloak:26.0.5`)
9 fixable CRITICAL, 107 fixable HIGH. The CRITICALs:

| Component | Fixed in | Note |
| --- | --- | --- |
| `org.keycloak:keycloak-services` 26.0.5 (CVE-2026-18963, unauthenticated account takeover) | 26.4.15 / 26.6.6 / 26.7.2 | Needs a Keycloak upgrade; many other HIGH Keycloak CVEs share the same fix line. |
| `org.bouncycastle:bcprov-jdk18on` 1.78.1 (2 CVEs) | 1.80.2+ / 1.85 | Bundled with Keycloak. |
| `io.netty:netty-handler` 4.1.111 | 4.1.137 | Bundled with Keycloak. |
| `org.freemarker:freemarker` 2.3.32 | 2.3.35 | Bundled with Keycloak. |
| `java-21-openjdk-headless`, `ca-certificates` (OS packages) | newer UBI packages | Rebuilding on a refreshed base image picks these up. |

**Decision needed:** `USE_CASES.md` pins Keycloak 26.0.5. Most of these are only fixable by moving the pin to a patched 26.x
release (re-run `scripts/ci_smoke.sh` after changing it; the realm contract and live suites should be unaffected). Until
then the scan is report-only. Do not expose this image to the internet at 26.0.5.
