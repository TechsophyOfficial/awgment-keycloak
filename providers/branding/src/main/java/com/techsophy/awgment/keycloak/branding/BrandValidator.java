package com.techsophy.awgment.keycloak.branding;

import java.net.URI;
import java.net.URISyntaxException;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.function.BiConsumer;
import java.util.function.Function;
import java.util.regex.Pattern;

/**
 * Validates the allowlisted {@code awgment.brand.*} realm attributes. Pure function of its inputs (no Keycloak
 * types) so it is unit-testable. Anything absent or invalid is dropped (null) and reported to the optional
 * {@code onReject} callback with the ATTRIBUTE NAME ONLY (never the value, to avoid log injection).
 */
public final class BrandValidator {

    public static final String PREFIX = "awgment.brand.";
    /** Company sign-in policy attributes (not branding, but resolved and rendered the same way). */
    public static final String SSO_DOMAINS = "awgment.sso.domains", SSO_IDP_ALIAS = "awgment.sso.idpAlias";
    static final Pattern DOMAIN = Pattern.compile("^(?=.{4,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\\.)+[a-z]([a-z0-9-]{0,61}[a-z0-9])?$");
    static final Pattern IDP_ALIAS = Pattern.compile("^[a-z0-9][a-z0-9_-]{0,63}$");
    static final int MAX_SSO_DOMAINS = 20;
    static final Pattern HEX = Pattern.compile("^#[0-9A-Fa-f]{6}$");
    /** Theme-relative asset path, e.g. img/tenant-logo.svg. No traversal, no scheme. */
    static final Pattern LOCAL_PATH = Pattern.compile("^img/[A-Za-z0-9][A-Za-z0-9._/-]{0,200}$");
    /** Characters that could break out of a CSS url("...") or an HTML attribute, or smuggle whitespace/control chars. */
    static final Pattern UNSAFE_URL_CHARS = Pattern.compile("[\\s\\p{Cntrl}\"'`<>()\\\\{};,|^\\[\\]]");
    /** Assets are also bound into CSS custom properties, so query separators are refused there. */
    static final Pattern AMPERSAND = Pattern.compile("&");
    static final int MAX_URL = 512, MAX_TITLE = 80, MAX_LONG_TEXT = 160;

    private final List<String> allowedOrigins;

    public BrandValidator(String allowedOriginsSpec) {
        this.allowedOrigins = parseOrigins(allowedOriginsSpec);
    }

    /** Space- or comma-separated list of origins ({@code https://cdn.example.com[:port]}); invalid entries are ignored. */
    static List<String> parseOrigins(String spec) {
        List<String> out = new ArrayList<>();
        if (spec == null) return out;
        for (String raw : spec.trim().split("[\\s,]+")) {
            if (raw.isEmpty()) continue;
            String o = originOf(raw);
            if (o != null && !raw.substring(0, Math.min(raw.length(), 8)).toLowerCase(Locale.ROOT).startsWith("http://")) {
                // exact origin only: no path/query/fragment allowed in the allowlist entry
                URI u = parse(raw);
                if (u != null && (u.getRawPath() == null || u.getRawPath().isEmpty()) && u.getRawQuery() == null && u.getRawFragment() == null)
                    out.add(o);
            }
        }
        return out;
    }

    public List<String> allowedOrigins() { return allowedOrigins; }

    public AwgmentBrand resolve(Function<String, String> realmAttribute, BiConsumer<String, String> onReject) {
        BiConsumer<String, String> rej = onReject == null ? (a, b) -> { } : onReject;
        String logo = asset(realmAttribute, "logoUrl", rej);
        String favicon = asset(realmAttribute, "faviconUrl", rej);
        String background = asset(realmAttribute, "backgroundUrl", rej);
        String primary = color(realmAttribute, "primaryColor", rej);
        String accent = color(realmAttribute, "accentColor", rej);
        String title = text(realmAttribute, "title", MAX_TITLE, rej);
        String subtitle = text(realmAttribute, "subtitle", MAX_LONG_TEXT, rej);
        String footer = text(realmAttribute, "footerText", MAX_LONG_TEXT, rej);
        String support = support(realmAttribute, rej);
        List<String> ssoDomains = ssoDomains(realmAttribute, rej);
        String ssoIdp = ssoDomains.isEmpty() ? null : ssoIdpAlias(realmAttribute, rej);
        if (ssoIdp == null) ssoDomains = List.of();
        return new AwgmentBrand(logo, favicon, background, primary, accent, title, subtitle, footer, support, ssoDomains, ssoIdp);
    }

    // ---- individual validators -------------------------------------------------------------------------

    private String color(Function<String, String> attr, String key, BiConsumer<String, String> rej) {
        String v = attr.apply(PREFIX + key);
        if (isBlank(v)) return null;
        if (!HEX.matcher(v).matches()) { rej.accept(PREFIX + key, "not a #RRGGBB color"); return null; }
        return v;
    }

    private String text(Function<String, String> attr, String key, int max, BiConsumer<String, String> rej) {
        String v = attr.apply(PREFIX + key);
        if (isBlank(v)) return null;
        v = v.trim();
        if (v.length() > max) { rej.accept(PREFIX + key, "too long"); return null; }
        for (int i = 0; i < v.length(); i++) {
            if (Character.isISOControl(v.charAt(i))) { rej.accept(PREFIX + key, "control characters"); return null; }
        }
        return v; // HTML-escaped by FreeMarker at render time
    }

    private String asset(Function<String, String> attr, String key, BiConsumer<String, String> rej) {
        String v = attr.apply(PREFIX + key);
        if (isBlank(v)) return null;
        if (v.length() > MAX_URL) { rej.accept(PREFIX + key, "too long"); return null; }
        if (LOCAL_PATH.matcher(v).matches() && !v.contains("..") && !v.contains("//")) return v;
        String httpsOrigin = AMPERSAND.matcher(v).find() ? null : checkedHttps(v);
        if (httpsOrigin == null) { rej.accept(PREFIX + key, "not an https URL"); return null; }
        if (!allowedOrigins.contains(httpsOrigin)) { rej.accept(PREFIX + key, "origin not allowlisted"); return null; }
        return v;
    }

    /** Space- or comma-separated email domains; the whole list is dropped if any entry is invalid. */
    private List<String> ssoDomains(Function<String, String> attr, BiConsumer<String, String> rej) {
        String v = attr.apply(SSO_DOMAINS);
        if (isBlank(v)) return List.of();
        List<String> out = new ArrayList<>();
        for (String raw : v.trim().toLowerCase(Locale.ROOT).split("[\\s,]+")) {
            if (raw.isEmpty()) continue;
            if (!DOMAIN.matcher(raw).matches()) { rej.accept(SSO_DOMAINS, "not a domain list"); return List.of(); }
            if (!out.contains(raw)) out.add(raw);
        }
        if (out.size() > MAX_SSO_DOMAINS) { rej.accept(SSO_DOMAINS, "too many domains"); return List.of(); }
        return out;
    }

    private String ssoIdpAlias(Function<String, String> attr, BiConsumer<String, String> rej) {
        String v = attr.apply(SSO_IDP_ALIAS);
        if (isBlank(v)) return "office365";
        if (!IDP_ALIAS.matcher(v.trim()).matches()) { rej.accept(SSO_IDP_ALIAS, "not an identity provider alias"); return null; }
        return v.trim();
    }

    private String support(Function<String, String> attr, BiConsumer<String, String> rej) {
        String v = attr.apply(PREFIX + "supportUrl");
        if (isBlank(v)) return null;
        if (v.length() > MAX_URL) { rej.accept(PREFIX + "supportUrl", "too long"); return null; }
        if (checkedHttps(v) == null) { rej.accept(PREFIX + "supportUrl", "not an https URL"); return null; }
        return v;
    }

    /** Returns the lower-cased origin if {@code v} is a clean absolute https URL, else null. */
    private static String checkedHttps(String v) {
        if (UNSAFE_URL_CHARS.matcher(v).find()) return null;
        URI u = parse(v);
        if (u == null || !"https".equalsIgnoreCase(u.getScheme())) return null;
        if (u.getRawUserInfo() != null) return null;           // https://allowed.example@evil.example/
        String host = u.getHost();
        if (host == null || host.isEmpty()) return null;
        return originOf(v);
    }

    static String originOf(String v) {
        URI u = parse(v);
        if (u == null || u.getScheme() == null || u.getHost() == null) return null;
        String port = u.getPort() == -1 ? "" : ":" + u.getPort();
        return u.getScheme().toLowerCase(Locale.ROOT) + "://" + u.getHost().toLowerCase(Locale.ROOT) + port;
    }

    private static URI parse(String v) {
        try { return new URI(v); } catch (URISyntaxException e) { return null; }
    }

    private static boolean isBlank(String s) { return s == null || s.trim().isEmpty(); }
}
