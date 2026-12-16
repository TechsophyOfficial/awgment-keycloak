#!/usr/bin/env python3
"""Mutation tests: the k8s and repo-hygiene gates must FAIL on bad input. Run: python3 scripts/test_checks.py"""
import os, shutil, subprocess, sys, tempfile, unittest
S = os.path.dirname(os.path.abspath(__file__)); K8S = os.path.join(S, "..", "k8s")

def k8s(mut):
    d = tempfile.mkdtemp(); shutil.copytree(K8S, os.path.join(d, "k8s")); p = os.path.join(d, "k8s")
    mut(p); r = subprocess.run([sys.executable, os.path.join(S, "check_k8s.py"), p], capture_output=True, text=True); shutil.rmtree(d)
    return r.returncode, r.stdout

def sub(fname, a, b):
    def m(p):
        f = os.path.join(p, fname); s = open(f).read(); assert a in s, a; open(f, "w").write(s.replace(a, b))
    return m

class K(unittest.TestCase):
    def test_baseline(self): self.assertEqual(k8s(lambda p: None)[0], 0)
    def fails(self, fname, a, b, needle):
        rc, out = k8s(sub(fname, a, b)); self.assertEqual(rc, 1, out); self.assertIn(needle, out)
    def test_probe_on_http_port(self): self.fails("deployment.yaml", "path: /health/ready, port: management", "path: /health/ready, port: http", "readinessProbe")
    def test_priv_esc(self): self.fails("deployment.yaml", "allowPrivilegeEscalation: false", "allowPrivilegeEscalation: true", "allowPrivilegeEscalation")
    def test_caps(self): self.fails("deployment.yaml", 'drop: ["ALL"]', 'drop: ["NET_RAW"]', "capabilities")
    def test_latest(self): self.fails("deployment.yaml", "26.8.3-CHANGE_ME", "latest", "pinned")
    def test_no_limits(self): self.fails("deployment.yaml", "limits: {cpu:", "xlimits: {cpu:", "requests AND limits")
    def test_secret_in_configmap(self): self.fails("configmap.yaml", "  KC_DB: postgres", '  KC_DB: postgres\n  KC_DB_PASSWORD: hunter2', "looks like a secret")
    def test_proxy_headers(self): self.fails("configmap.yaml", "KC_PROXY_HEADERS: xforwarded", "KC_PROXY_HEADERS: none", "KC_PROXY_HEADERS")
    def test_hostname_http(self): self.fails("configmap.yaml", "KC_HOSTNAME: https://", "KC_HOSTNAME: http://", "KC_HOSTNAME")
    def test_service_exposes_mgmt(self): self.fails("service.yaml", "    - {name: http, port: 8080, targetPort: http, protocol: TCP}", "    - {name: http, port: 8080, targetPort: http, protocol: TCP}\n    - {name: mgmt, port: 9000, targetPort: management}", "only port 8080")
    def test_real_secret_committed(self):
        def m(p): shutil.copy(os.path.join(p, "secret.example.yaml"), os.path.join(p, "secret.yaml"))
        rc, out = k8s(m); self.assertEqual(rc, 1); self.assertIn("real Secret", out)

class H(unittest.TestCase):
    def run_in_repo(self, files):
        d = tempfile.mkdtemp(); subprocess.run(["git", "init", "-q"], cwd=d)
        os.makedirs(os.path.join(d, "scripts")); shutil.copy(os.path.join(S, "check_repo_hygiene.py"), os.path.join(d, "scripts"))
        for n, c in files.items():
            os.makedirs(os.path.dirname(os.path.join(d, n)) or d, exist_ok=True); open(os.path.join(d, n), "w").write(c)
        subprocess.run(["git", "add", "-A"], cwd=d)
        r = subprocess.run([sys.executable, "scripts/check_repo_hygiene.py"], cwd=d, capture_output=True, text=True); shutil.rmtree(d); return r.returncode, r.stdout
    def test_clean(self): self.assertEqual(self.run_in_repo({"README.md": "hi"})[0], 0)
    def test_jar(self): self.assertEqual(self.run_in_repo({"standalone/deployments/x.jar": "x"})[0], 1)
    def test_private_key(self): self.assertEqual(self.run_in_repo({"a.txt.md": "-----BEGIN RSA " + "PRIVATE KEY-----\nabc"})[0], 1)
    def test_cdn_in_theme(self): self.assertEqual(self.run_in_repo({"themes/a/login/x.ftl": '<script src="https://cdnjs.cloudflare.com/a.js">'})[0], 1)
    def test_env_file(self): self.assertEqual(self.run_in_repo({".env": "A=1"})[0], 1)
    def test_literal_realm_secret(self): self.assertEqual(self.run_in_repo({"realms/x.json": '{"clients":[{"secret":"hunter2"}]}'})[0], 1)
    def test_placeholder_secret_ok(self): self.assertEqual(self.run_in_repo({"realms/x.json": '{"clients":[{"secret":"${X}"}]}'})[0], 0)
    def test_latest_tag(self): self.assertEqual(self.run_in_repo({"Dockerfile": "FROM foo:" + "latest"})[0], 1)
if __name__ == "__main__": unittest.main()
