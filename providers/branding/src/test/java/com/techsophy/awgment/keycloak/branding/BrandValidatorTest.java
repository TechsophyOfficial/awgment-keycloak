package com.techsophy.awgment.keycloak.branding;

import static org.junit.jupiter.api.Assertions.*;

import java.util.*;
import org.junit.jupiter.api.Test;

class BrandValidatorTest {
    private final BrandValidator v = new BrandValidator("https://cdn.tenant.example https://assets.other.example:8443");

    private AwgmentBrand resolve(Map<String, String> m, List<String> rejected) {
        return v.resolve(k -> m.get(k), (a, w) -> rejected.add(a));
    }
    private AwgmentBrand one(String key, String value) { return resolve(Map.of("awgment.brand." + key, value), new ArrayList<>()); }

    @Test void emptyRealmFallsBackToDefaults() {
        assertFalse(resolve(Map.of(), new ArrayList<>()).isCustomized());
    }

    @Test void validConfigIsAccepted() {
        Map<String, String> m = new HashMap<>();
        m.put("awgment.brand.logoUrl", "https://cdn.tenant.example/acme/logo.svg");
        m.put("awgment.brand.faviconUrl", "https://assets.other.example:8443/f.ico");
        m.put("awgment.brand.backgroundUrl", "img/awgment-bg.svg");
        m.put("awgment.brand.primaryColor", "#0A1b2C");
        m.put("awgment.brand.accentColor", "#ff0000");
        m.put("awgment.brand.title", "Acme Corp");
        m.put("awgment.brand.subtitle", "Sign in to Acme");
        m.put("awgment.brand.footerText", "© Acme 2026");
        m.put("awgment.brand.supportUrl", "https://help.acme.example/support?x=1");
        List<String> rej = new ArrayList<>();
        AwgmentBrand b = resolve(m, rej);
        assertTrue(rej.isEmpty(), rej.toString());
        assertEquals("https://cdn.tenant.example/acme/logo.svg", b.getLogo());
        assertEquals("#0A1b2C", b.getPrimaryColor());
        assertEquals("Acme Corp", b.getTitle());
        assertEquals("https://help.acme.example/support?x=1", b.getSupportUrl());
        assertEquals("img/awgment-bg.svg", b.getBackground());
    }

    @Test void badColorsRejected() {
        for (String c : new String[]{"#000;background:url(https://evil.example/x)", "red", "#fff", "#12345G", "#1234567", "#000000}body{x:y", " #000000\n", "url(x)", "#000000;"})
            assertNull(one("primaryColor", c).getPrimaryColor(), c);
    }

    @Test void badAssetUrlsRejected() {
        String[] bad = {
            "javascript:alert(1)", "data:image/svg+xml;base64,AAAA", "http://cdn.tenant.example/logo.png",
            "https://evil.example/x.png", "https://cdn.tenant.example.evil.example/x.png",
            "https://cdn.tenant.example@evil.example/x.png", "https://evil.example/@cdn.tenant.example/x.png",
            "//cdn.tenant.example/x.png", "https://cdn.tenant.example/x.png\");background:url(//evil.example", "https://cdn.tenant.example/a b.png",
            "https://cdn.tenant.example/x'.png", "https://cdn.tenant.example/x.png)", "https://cdn.tenant.example:9999/x.png",
            "img/../../etc/passwd", "img//x.png", "/etc/passwd", "file:///etc/passwd", "https://", "https:///x.png",
            "https://cdn.tenant.example/\u0000x.png", "https://cdn.tenant.example/x.png\nSet-Cookie:a=b", "https://cdn.tenant.example/<script>", "https://cdn.tenant.example/x.png?a=1&b=2",
            "https://cdn.tenant.example/" + "a".repeat(600)};
        for (String u : bad) {
            assertNull(one("logoUrl", u).getLogo(), u);
            assertNull(one("faviconUrl", u).getFavicon(), u);
            assertNull(one("backgroundUrl", u).getBackground(), u);
        }
    }

    @Test void allowlistMatchingIsCaseInsensitiveOnHostAndExact() {
        assertNotNull(one("logoUrl", "https://CDN.Tenant.Example/x.png").getLogo());
        assertNull(one("logoUrl", "https://tenant.example/x.png").getLogo());
        assertNotNull(one("logoUrl", "https://assets.other.example:8443/x.png").getLogo());
    }

    @Test void emptyAllowlistRejectsAllRemoteAssetsButKeepsLocal() {
        BrandValidator none = new BrandValidator("");
        assertNull(none.resolve(k -> "https://cdn.tenant.example/x.png", null).getLogo());
        assertEquals("img/x.svg", none.resolve(k -> "img/x.svg", null).getLogo());
    }

    @Test void allowlistEntriesMustBeCleanHttpsOrigins() {
        assertEquals(List.of("https://a.example", "https://b.example:444"),
                BrandValidator.parseOrigins("https://a.example, https://b.example:444 http://insecure.example https://c.example/path *"));
    }

    @Test void supportUrlMustBeHttps() {
        for (String u : new String[]{"javascript:alert(1)", "data:text/html,x", "http://help.example", "mailto:a@b.c", "https://u:p@help.example/", "ftp://x"})
            assertNull(one("supportUrl", u).getSupportUrl(), u);
        assertNotNull(one("supportUrl", "https://anything.example/help?a=1&b=2").getSupportUrl());
    }

    @Test void textLengthAndControlCharsEnforced() {
        assertNotNull(one("title", "a".repeat(80)).getTitle());
        assertNull(one("title", "a".repeat(81)).getTitle());
        assertNotNull(one("subtitle", "a".repeat(160)).getSubtitle());
        assertNull(one("subtitle", "a".repeat(161)).getSubtitle());
        assertNull(one("footerText", "ok\u0007bell").getFooterText());
        assertNull(one("title", "line1\nline2").getTitle());
        assertNull(one("title", "   ").getTitle());
    }

    @Test void htmlInTextIsKeptVerbatimForFreeMarkerToEscape() {
        // The validator does not mangle text; escaping is the template's job (covered by the live test).
        assertEquals("<script>alert(1)</script>", one("title", "<script>alert(1)</script>").getTitle());
    }

    @Test void rejectionReportsAttributeNameNotValue() {
        List<String> rej = new ArrayList<>();
        resolve(Map.of("awgment.brand.primaryColor", "SECRET-VALUE"), rej);
        assertEquals(List.of("awgment.brand.primaryColor"), rej);
    }

    @Test void oneBadValueDoesNotAffectOthers() {
        Map<String, String> m = Map.of("awgment.brand.primaryColor", "nope", "awgment.brand.accentColor", "#112233", "awgment.brand.title", "T");
        AwgmentBrand b = resolve(m, new ArrayList<>());
        assertNull(b.getPrimaryColor()); assertEquals("#112233", b.getAccentColor()); assertEquals("T", b.getTitle());
    }

    // ---- company sign-in policy (awgment.sso.*)
    @Test void ssoDomainsAreNormalisedWithDefaultAlias() {
        AwgmentBrand b = resolve(Map.of("awgment.sso.domains", " Techsophy.com, techsophy.in  techsophy.com"), new ArrayList<>());
        assertEquals(List.of("techsophy.com", "techsophy.in"), b.getSsoDomains());
        assertEquals("office365", b.getSsoIdpAlias());
    }

    @Test void ssoCustomAlias() {
        AwgmentBrand b = resolve(Map.of("awgment.sso.domains", "acme.example", "awgment.sso.idpAlias", "entra-acme"), new ArrayList<>());
        assertEquals("entra-acme", b.getSsoIdpAlias());
    }

    @Test void ssoInvalidEntryDropsWholeList() {
        for (String bad : new String[] {"techsophy.com, \"><script>", "*.techsophy.com", "localhost", "techsophy.com/x", "a@b.com"}) {
            List<String> rej = new ArrayList<>();
            AwgmentBrand b = resolve(Map.of("awgment.sso.domains", bad), rej);
            assertTrue(b.getSsoDomains().isEmpty(), bad);
            assertNull(b.getSsoIdpAlias(), bad);
            assertEquals(List.of("awgment.sso.domains"), rej, bad);
        }
    }

    @Test void ssoBadAliasDisablesPolicy() {
        List<String> rej = new ArrayList<>();
        AwgmentBrand b = resolve(Map.of("awgment.sso.domains", "acme.example", "awgment.sso.idpAlias", "x\" onclick=1"), rej);
        assertTrue(b.getSsoDomains().isEmpty());
        assertEquals(List.of("awgment.sso.idpAlias"), rej);
    }

    @Test void ssoAbsentByDefault() {
        AwgmentBrand b = resolve(Map.of(), new ArrayList<>());
        assertTrue(b.getSsoDomains().isEmpty());
        assertNull(b.getSsoIdpAlias());
    }
}
