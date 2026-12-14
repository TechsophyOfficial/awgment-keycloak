# awgment-keycloak

Keycloak identity provider for the Awgment platform.

> **Status: migrating to Keycloak 26 (Quarkus).** Legacy WildFly configuration,
> SPIs, the v1 realm import, plaintext `docker.env` and the customer themes have
> been removed. The Dockerfile, realm templates, themes, Kubernetes manifests and
> CI are being rebuilt per [USE_CASES.md](USE_CASES.md). The previous
> implementation is archived at tag `legacy-v1-baseline`.

## Local development

```bash
cp .env.example .env            # dev-only placeholder secrets; edit as needed
scripts/render-realms.sh        # renders realm-templates/ -> realms/ (platform, acme, mock-entra)
docker compose up -d
```

- Keycloak: `http://localhost:8080` (health/metrics on `:9000`), Mailpit UI: `http://localhost:8025`.
- Realm templates live in `realm-templates/` and contain `${ENV}` placeholders only (no secrets).
- Contract check: `python3 scripts/verify_realm.py realms/acme-realm.json`; tests: `python3 scripts/test_verify_realm.py`.
