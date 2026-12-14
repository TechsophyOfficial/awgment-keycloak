#!/usr/bin/env python3
"""Static theme hygiene check (CI-friendly): fails on inline event handlers, external URLs, banned legacy assets.
Usage: check_theme_hygiene.py [themes/awgment]"""
import os, re, sys
root = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "themes", "awgment")
ALLOWED_HOSTS = ("www.w3.org",)                       # XML namespaces in SVG
BANNED = ("jquery", "cloudinary", "googleapis", "gstatic", "zocial", "Send OTP", "Enter Password", "Workflow Modeler", "FormIO")
bad = []
for d, _, files in os.walk(root):
    for n in files:
        p = os.path.join(d, n)
        if n.endswith((".png", ".ico", ".jpg", ".gif", ".woff", ".woff2")): continue
        s = open(p, errors="replace").read()
        rel = os.path.relpath(p, root)
        if n.endswith((".ftl", ".html")) and re.search(r"\son[a-z]+\s*=", s, re.I): bad.append(f"{rel}: inline event handler")
        if n.endswith((".ftl", ".html")) and re.search(r"""href\s*=\s*["']\s*javascript:""", s, re.I): bad.append(f"{rel}: javascript: URL")
        for u in re.findall(r"https?://([A-Za-z0-9.-]+)", s):
            if u not in ALLOWED_HOSTS: bad.append(f"{rel}: external host {u}")
        for w in BANNED:
            if w.lower() in s.lower(): bad.append(f"{rel}: banned token '{w}'")
for b in sorted(set(bad)): print("VIOLATION", b)
print("theme hygiene:", "FAIL" if bad else "OK"); sys.exit(1 if bad else 0)
