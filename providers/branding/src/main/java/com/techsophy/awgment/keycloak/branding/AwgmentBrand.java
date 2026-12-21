package com.techsophy.awgment.keycloak.branding;

import java.util.List;

/**
 * Immutable, already-validated branding values exposed to FreeMarker as {@code awgmentBrand}.
 * Every getter returns {@code null} when the value is absent or was rejected, so templates fall back
 * to the Awgment defaults. Text values are plain text: the template must output them with FreeMarker
 * HTML auto-escaping (never {@code ?no_esc}).
 */
public final class AwgmentBrand {

    public static final AwgmentBrand DEFAULT = new AwgmentBrand(null, null, null, null, null, null, null, null, null, List.of(), null);

    private final String logo, favicon, background, primaryColor, accentColor, title, subtitle, footerText, supportUrl;
    private final List<String> ssoDomains;
    private final String ssoIdpAlias;

    AwgmentBrand(String logo, String favicon, String background, String primaryColor, String accentColor,
                 String title, String subtitle, String footerText, String supportUrl, List<String> ssoDomains, String ssoIdpAlias) {
        this.logo = logo; this.favicon = favicon; this.background = background;
        this.primaryColor = primaryColor; this.accentColor = accentColor;
        this.title = title; this.subtitle = subtitle; this.footerText = footerText; this.supportUrl = supportUrl;
        this.ssoDomains = List.copyOf(ssoDomains); this.ssoIdpAlias = ssoIdpAlias;
    }

    /** https URL on an allowlisted origin, or a theme-relative path ({@code img/...}). */
    public String getLogo() { return logo; }
    public String getFavicon() { return favicon; }
    public String getBackground() { return background; }
    /** Strict {@code #RRGGBB}. */
    public String getPrimaryColor() { return primaryColor; }
    public String getAccentColor() { return accentColor; }
    public String getTitle() { return title; }
    public String getSubtitle() { return subtitle; }
    public String getFooterText() { return footerText; }
    public String getSupportUrl() { return supportUrl; }
    /**
     * Email domains of the company's own staff (realm attribute {@code awgment.sso.domains}): they sign in through the
     * company identity provider, never with a password. Lower-case DNS names; empty when not configured.
     */
    public List<String> getSsoDomains() { return ssoDomains; }
    /** Alias of that identity provider ({@code awgment.sso.idpAlias}, default {@code office365}); null when no domains. */
    public String getSsoIdpAlias() { return ssoIdpAlias; }

    public boolean isCustomized() {
        return logo != null || favicon != null || background != null || primaryColor != null || accentColor != null
                || title != null || subtitle != null || footerText != null || supportUrl != null;
    }
}
