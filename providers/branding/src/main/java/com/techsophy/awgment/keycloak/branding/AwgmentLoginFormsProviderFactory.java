package com.techsophy.awgment.keycloak.branding;

import org.keycloak.Config;
import org.keycloak.forms.login.LoginFormsProvider;
import org.keycloak.forms.login.freemarker.FreeMarkerLoginFormsProviderFactory;
import org.keycloak.models.KeycloakSession;

/**
 * Registers the branding-aware login forms provider (id {@code awgment}). Allowed asset origins come from the
 * {@code AWGMENT_BRAND_ALLOWED_ORIGINS} environment variable (space/comma separated), read once at startup.
 */
public class AwgmentLoginFormsProviderFactory extends FreeMarkerLoginFormsProviderFactory {

    public static final String ID = "awgment";
    public static final String ENV_ALLOWED_ORIGINS = "AWGMENT_BRAND_ALLOWED_ORIGINS";
    private volatile BrandValidator validator = new BrandValidator(null);

    @Override
    public void init(Config.Scope config) {
        validator = new BrandValidator(System.getenv(ENV_ALLOWED_ORIGINS));
    }

    @Override
    public LoginFormsProvider create(KeycloakSession session) {
        return new AwgmentLoginFormsProvider(session, validator);
    }

    @Override
    public String getId() { return ID; }

    /** Higher than the stock "freemarker" provider so this one wins even without explicit selection. */
    @Override
    public int order() { return 100; }
}
