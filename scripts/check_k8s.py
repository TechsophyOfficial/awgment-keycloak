#!/usr/bin/env python3
"""UC-KCIMG-03 gate: asserts the hardening acceptance criteria on k8s/ (needs PyYAML). Usage: check_k8s.py [k8s-dir]"""
import glob, os, re, sys, yaml
d = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "k8s")
docs = []
for p in sorted(glob.glob(os.path.join(d, "*.yaml"))):
    if p.endswith("kustomization.yaml"): continue
    docs += [(os.path.basename(p), x) for x in yaml.safe_load_all(open(p)) if x]
bad = []
def need(c, m):
    if not c: bad.append(m)
kind = lambda k: [(n, x) for n, x in docs if x["kind"] == k]
SECRET_RE = re.compile(r"(PASSWORD|SECRET|TOKEN|PRIVATE_KEY|API_KEY|USERNAME)$")
for n, x in docs:
    need(x["kind"] != "Secret" or n.endswith(".example.yaml"), f"{n}: real Secret manifests must not be committed")
for n, cm in kind("ConfigMap"):
    for k, v in cm.get("data", {}).items():
        need(not SECRET_RE.search(k), f"{n}: ConfigMap key {k} looks like a secret")
        need("://" not in str(v) or "@" not in str(v).split("://", 1)[1].split("/", 1)[0], f"{n}: ConfigMap value for {k} embeds credentials")
cfg = (kind("ConfigMap")[0][1]["data"] if kind("ConfigMap") else {})
need(cfg.get("KC_PROXY_HEADERS") == "xforwarded", "KC_PROXY_HEADERS must be xforwarded")
host = cfg.get("KC_HOSTNAME", ""); need(host.startswith("https://") and "localhost" not in host, "KC_HOSTNAME must be an explicit https URL")
need(cfg.get("KC_HOSTNAME_STRICT") == "true", "KC_HOSTNAME_STRICT must be true")
(_, dep), = kind("Deployment")
pod = dep["spec"]["template"]["spec"]; c, = pod["containers"]
need(pod.get("securityContext", {}).get("runAsNonRoot") is True, "pod runAsNonRoot must be true")
need(pod.get("automountServiceAccountToken") is False, "service account token must not be mounted")
need(pod["securityContext"].get("seccompProfile", {}).get("type") == "RuntimeDefault", "seccompProfile RuntimeDefault required")
sc = c.get("securityContext", {})
need(sc.get("allowPrivilegeEscalation") is False, "allowPrivilegeEscalation must be false")
need(sc.get("capabilities", {}).get("drop") == ["ALL"], "capabilities.drop must be [ALL]")
need(sc.get("readOnlyRootFilesystem") is True, "readOnlyRootFilesystem must be true")
need(not sc.get("privileged"), "container must not be privileged")
need(":" in c["image"] and not c["image"].endswith(":latest"), "image must be pinned (no :latest)")
r = c.get("resources", {})
need(all(k in r.get("requests", {}) for k in ("cpu", "memory")) and all(k in r.get("limits", {}) for k in ("cpu", "memory")), "cpu/memory requests AND limits required")
ports = {p["name"]: p["containerPort"] for p in c["ports"]}
need(ports.get("http") == 8080 and ports.get("management") == 9000, "ports: http 8080 and management 9000 required")
for probe, path in (("startupProbe", "/health/started"), ("readinessProbe", "/health/ready"), ("livenessProbe", "/health/live")):
    g = c.get(probe, {}).get("httpGet", {})
    need(g.get("path") == path and g.get("port") in ("management", 9000), f"{probe} must GET {path} on the management port (9000)")
refs = {k: v["name"] for e in c.get("envFrom", []) for k, v in e.items()}
need(refs.get("secretRef") == "keycloak-secrets" and refs.get("configMapRef") == "keycloak-config", "env must come from ConfigMap keycloak-config + Secret keycloak-secrets")
need(not any("value" in e and SECRET_RE.search(e["name"]) for e in c.get("env", [])), "no inline secret env values")
(_, svc), = kind("Service")
need([p["port"] for p in svc["spec"]["ports"]] == [8080], "Service must expose only port 8080 (never 9000)")
for n, ing in kind("Ingress"):
    need(bool(ing["spec"].get("tls")), "Ingress must terminate TLS")
    need(any(h["host"] == host.replace("https://", "") for h in [r_ for r_ in ing["spec"]["rules"]]), "Ingress host must equal KC_HOSTNAME")
need(bool(kind("PodDisruptionBudget")) and bool(kind("NetworkPolicy")), "PDB and NetworkPolicy required")
for b in bad: print("VIOLATION", b)
print("k8s hardening:", "FAIL" if bad else "OK"); sys.exit(1 if bad else 0)
