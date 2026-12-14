# Per-tenant login branding (UC-THM-04)

One `themes/awgment` login theme serves every tenant. Branding is read at render time from admin-managed realm
attributes by the `awgment` login-forms provider (`providers/branding`, jar built by `scripts/build-providers.sh`
or the Dockerfile `providers` stage). No image rebuild is needed to change a tenant's look.

| Realm attribute (`awgment.brand.*`) | Rule | Fallback |
| --- | --- | --- |
| `primaryColor`, `accentColor` | `^#[0-9A-Fa-f]{6}$` | Awgment colors |
| `logoUrl`, `faviconUrl`, `backgroundUrl` | `https://` URL on an origin in `AWGMENT_BRAND_ALLOWED_ORIGINS`, or theme-local `img/...`; max 512 chars; no `& " ' ( ) ; , \ <space>` etc. | Awgment assets |
| `title` (80), `subtitle` (160), `footerText` (160) | plain text, no control chars; HTML-escaped by FreeMarker | realm display name / none |
| `supportUrl` | any `https://` URL without credentials; max 512 | link omitted |

An invalid value is dropped on its own (the rest still apply); rejections are logged at DEBUG with the attribute name only.

## Configuration
- `AWGMENT_BRAND_ALLOWED_ORIGINS`: space/comma separated https origins, no paths. Read by the provider and
  imported into each realm's CSP `img-src` (`browserSecurityHeaders` in the realm templates). Empty = theme-local assets only.
- The provider is selected with `--spi-login-forms--provider=awgment` (baked in at build; `KC_SPI_LOGIN_FORMS__PROVIDER` in dev).
- Set attributes with the Admin API (`PUT /admin/realms/{realm}`, `attributes`) or Admin Console > Realm settings > Attributes (via the API in practice).

## Notes
- The provider extends a Keycloak *internal* SPI (`login-forms`); Keycloak logs `KC-SERVICES0047` at build. Re-verify on every Keycloak upgrade.
- Colors/logo/background are emitted in one inline `<style>` block. Keycloak's own login pages also use an inline importmap, so a strict `script-src`/`style-src` would need hashes/nonces; the realm CSP currently restricts frames, objects and images.
- Tests: `providers/branding` JUnit (12), `scripts/it_branding.py` (46 live checks).
