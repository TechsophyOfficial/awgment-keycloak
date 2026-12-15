# Kubernetes deployment (UC-KCIMG-03)

`kubectl apply -k k8s/` after creating the Secret out-of-band (see `k8s/secret.example.yaml`). Edit `KC_HOSTNAME`,
the Ingress host/TLS, and the image tag first. Gate: `python3 scripts/check_k8s.py` (CI) plus kubeconform schema validation.

| Concern | Implementation |
| --- | --- |
| Ports | Container 8080 (http) + 9000 (management). The Service exposes **only 8080**; `/health/*` and `/metrics` are never routed. |
| Probes | startup `/health/started`, readiness `/health/ready`, liveness `/health/live`, all on port 9000. |
| Config / secrets | Non-secret values in ConfigMap `keycloak-config`; DB + bootstrap admin credentials only in Secret `keycloak-secrets`. |
| Proxy / hostname | `KC_PROXY_HEADERS=xforwarded`, explicit https `KC_HOSTNAME`, `KC_HOSTNAME_STRICT=true`; TLS ends at the Ingress. |
| Hardening | non-root uid 1000, `allowPrivilegeEscalation: false`, `capabilities.drop: [ALL]`, read-only root fs (emptyDirs for `/tmp` and `/opt/keycloak/data`), `RuntimeDefault` seccomp, no service-account token, requests + limits, PDB, NetworkPolicy, `restricted` Pod Security namespace. |
| Image | pinned tag/digest from CI, never `:latest`. |

The same hardening flags are exercised by `scripts/ci_smoke.sh` (`--read-only --cap-drop ALL --security-opt no-new-privileges`, uid 1000),
so the image is proven to run under the Deployment's securityContext.

Notes: `KC_DB_URL_HOST` etc. assume a PostgreSQL service in the namespace, so adjust for a managed database. With 2 replicas Keycloak
clusters via Infinispan (`jdbc-ping`/default stack); the NetworkPolicy allows pod-to-pod traffic for that. Tenant realms are NOT imported in production; they are provisioned by `awgment-app-account`.
