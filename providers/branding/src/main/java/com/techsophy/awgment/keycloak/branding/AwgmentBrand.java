package com.techsophy.awgment.keycloak.branding;

/**
 * Immutable, already-validated branding values exposed to FreeMarker as {@code awgmentBrand}.
 * Every getter returns {@code null} when the value is absent or was rejected, so templates fall back
 * to the Awgment defaults. Text values are plain text: the template must output them with FreeMarker
 * HTML auto-escaping (never {@code ?no_esc}).
 */
public final class AwgmentBrand {

    public static final AwgmentBrand DEFAULT = new AwgmentBrand(null, null, null, null, null, null, null, null, null);

    private final String logo, favicon, background, primaryColor, accentColor, title, subtitle, footerText, supportUrl;

    AwgmentBrand(String logo, String favicon, String background, String primaryColor, String accentColor,
                 String title, String subtitle, String footerText, String supportUrl) {
        this.logo = logo; this.favicon = favicon; this.background = background;
        this.primaryColor = primaryColor; this.accentColor = accentColor;
        this.title = title; this.subtitle = subtitle; this.footerText = footerText; this.supportUrl = supportUrl;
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

    public boolean isCustomized() {
        return logo != null || favicon != null || background != null || primaryColor != null || accentColor != null
                || title != null || subtitle != null || footerText != null || supportUrl != null;
    }
}
