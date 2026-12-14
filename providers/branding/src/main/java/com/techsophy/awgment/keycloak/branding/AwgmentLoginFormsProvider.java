package com.techsophy.awgment.keycloak.branding;

import jakarta.ws.rs.core.Response;
import org.jboss.logging.Logger;
import org.keycloak.forms.login.freemarker.FreeMarkerLoginFormsProvider;
import org.keycloak.models.KeycloakSession;
import org.keycloak.models.RealmModel;
import org.keycloak.theme.Theme;

import java.util.Locale;

/** Stock FreeMarker login forms plus a sanitized, immutable {@code awgmentBrand} template attribute. */
public class AwgmentLoginFormsProvider extends FreeMarkerLoginFormsProvider {

    private static final Logger LOG = Logger.getLogger(AwgmentLoginFormsProvider.class);
    private final BrandValidator validator;

    public AwgmentLoginFormsProvider(KeycloakSession session, BrandValidator validator) {
        super(session);
        this.validator = validator;
    }

    @Override
    protected Response processTemplate(Theme theme, String templateName, Locale locale) {
        AwgmentBrand brand = AwgmentBrand.DEFAULT;
        try {
            RealmModel r = this.realm;
            if (r != null) {
                brand = validator.resolve(r::getAttribute,
                        (attr, why) -> LOG.debugf("Ignoring %s in realm %s: %s", attr, r.getName(), why));
            }
        } catch (RuntimeException e) {
            // Branding must never break authentication.
            LOG.warn("Brand resolution failed; using Awgment defaults", e);
            brand = AwgmentBrand.DEFAULT;
        }
        this.attributes.put("awgmentBrand", brand);
        return super.processTemplate(theme, templateName, locale);
    }
}
