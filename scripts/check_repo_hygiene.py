#!/usr/bin/env python3
"""UC-KCIMG-04 repo gate: fails on legacy WildFly/SPI artifacts, private keys, committed secrets and external CDN URLs.
Scans git-tracked files. Usage: check_repo_hygiene.py"""
import json, os, re, subprocess, sys
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
files = subprocess.check_output(["git", "ls-files"], cwd=ROOT, text=True).split("\n")
files = [f for f in files if f and os.path.exists(os.path.join(ROOT, f))]
bad = []
BIN_EXT = (".jar", ".ear", ".war", ".jks", ".p12", ".pfx", ".pem", ".key", ".keystore")
LEGACY_PATHS = ("standalone/", "imports/", "config/standalone.xml", "dev-ts-keycloak.yaml")
KEY_RE = re.compile(r"-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----")
CDN_RE = re.compile(r"https?://[^\s\"')]*(cloudinary|googleapis|gstatic|cdnjs|jsdelivr|unpkg|bootstrapcdn|jquery\.com)[^\s\"')]*", re.I)
TEXT_EXT = (".ftl", ".html", ".css", ".js", ".json", ".properties", ".yaml", ".yml", ".sh", ".py", ".md", ".java", ".xml")
for f in files:
    low = f.lower()
    if low.endswith(BIN_EXT): bad.append(f"{f}: binary/key artifact must not be committed")
    if any(low.startswith(p) or low == p for p in LEGACY_PATHS): bad.append(f"{f}: legacy WildFly-era path")
    if os.path.basename(f) == ".env" or (os.path.basename(f).startswith(".env.") and f != ".env.example"):
        bad.append(f"{f}: env file must not be committed")
    if not low.endswith(TEXT_EXT) and os.path.basename(f) not in ("Dockerfile", ".gitignore"): continue
    try: s = open(os.path.join(ROOT, f), errors="replace").read()
    except OSError: continue
    if KEY_RE.search(s): bad.append(f"{f}: private key material")
    if f.startswith(("themes/", "k8s/", "Dockerfile", "docker-compose.yml")) and CDN_RE.search(s): bad.append(f"{f}: external CDN URL")
    if "jboss/keycloak" in s and f != "scripts/check_repo_hygiene.py" and not f.endswith(".md"): bad.append(f"{f}: legacy jboss/keycloak reference")
    if re.search(r"FROM\s+\S+:latest", s): bad.append(f"{f}: image pinned to :latest")
    if f.endswith(".json") and f.startswith(("realm-templates/", "realms/")):
        def walk(o, path=""):
            if isinstance(o, dict):
                for k, v in o.items():
                    if k in ("secret", "clientSecret", "password", "value") and isinstance(v, str) and v and path.endswith(("credentials", "")) \
                       and k != "value" and not v.startswith("${"):
                        bad.append(f"{f}: literal {k} at {path or '/'} (use a ${{PLACEHOLDER}})")
                    walk(v, f"{path}/{k}")
            elif isinstance(o, list):
                for i, v in enumerate(o): walk(v, f"{path}[{i}]")
        walk(json.loads(s))
for b in sorted(set(bad)): print("VIOLATION", b)
print(f"repo hygiene ({len(files)} tracked files):", "FAIL" if bad else "OK"); sys.exit(1 if bad else 0)
