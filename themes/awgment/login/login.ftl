<#import "template.ftl" as layout>
<#import "field.ftl" as field>
<#import "buttons.ftl" as buttons>
<#import "social-providers.ftl" as identityProviders>
<#import "passkeys.ftl" as passkeys>
<@layout.registrationLayout displayMessage=!messagesPerField.existsError('username','password') displayInfo=realm.password && realm.registrationAllowed && !registrationDisabled??; section>
<!-- template: login.ftl -->

    <#if section = "header">
        ${msg("awgmentWelcome")}
    <#elseif section = "form">
        <#-- Company sign-in policy (realm attributes awgment.sso.*): staff email domains use the company IdP, never a password -->
        <#assign brand = awgmentBrand!{}>
        <#if brand.ssoIdpAlias?? && social.providers??>
            <#list social.providers as p><#if p.alias == brand.ssoIdpAlias><#assign ssoLoginUrl = p.loginUrl></#if></#list>
        </#if>
        <#-- name the application that asked for the sign-in (its client name, localised), so one shared page serves every app -->
        <#assign appName = (client?? && client.name?has_content)?then(advancedMsg(client.name), "")>
        <p class="awg-card-lead"><#if appName?has_content>${msg("awgmentLoginLeadApp", appName)}<#else>${msg("awgmentLoginLead")}</#if></p>
        <#-- Office 365 first: company staff sign in with their work account; the email form below is for invited externals -->
        <#if ssoLoginUrl??>
            <a id="awgment-sso-primary" class="awg-sso-btn" data-once-link data-disabled-class="awg-sso-btn-busy" href="${ssoLoginUrl}">
                <svg class="awg-ms" viewBox="0 0 21 21" aria-hidden="true"><rect x="1" y="1" width="9" height="9" fill="#f25022"/><rect x="11" y="1" width="9" height="9" fill="#7fba00"/><rect x="1" y="11" width="9" height="9" fill="#00a4ef"/><rect x="11" y="11" width="9" height="9" fill="#ffb900"/></svg>
                <span>${msg("awgmentSsoNudgeButton")}</span>
                <svg class="awg-arrow" viewBox="0 0 16 16" aria-hidden="true"><path d="M3 8h9M8.5 4.5 12 8l-3.5 3.5" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>
            </a>
            <p class="awg-sso-note">${msg("awgmentSsoNote")}</p>
            <#if realm.password><div class="awg-divider"><span>${msg("awgmentOrEmail")}</span></div></#if>
        </#if>
        <div id="kc-form">
          <div id="kc-form-wrapper">
            <#if realm.password>
                <form id="kc-form-login" class="${properties.kcFormClass!}<#if ssoLoginUrl??> awg-has-sso</#if>" data-awgment-disable-on-submit="true"<#if ssoLoginUrl??> data-awgment-sso-domains="${brand.ssoDomains?join(' ')}"</#if> action="${url.loginAction}" method="post" novalidate="novalidate">
                    <#if !usernameHidden??>
                        <#assign label>
                            <#if !realm.loginWithEmailAllowed>${msg("username")}<#elseif !realm.registrationEmailAsUsername>${msg("usernameOrEmail")}<#else>${msg("email")}</#if>
                        </#assign>
                        <@field.input name="username" label=label error=messagesPerField.getFirstError('username','password')
                            autofocus=true autocomplete="${(enableWebAuthnConditionalUI?has_content)?then('username webauthn', 'username')}" value=login.username!'' />
                        <@field.password name="password" label=msg("password") error="" forgotPassword=realm.resetPasswordAllowed autofocus=usernameHidden?? autocomplete="current-password">
                            <#if realm.rememberMe && !usernameHidden??>
                                <@field.checkbox name="rememberMe" label=msg("rememberMe") value=login.rememberMe?? />
                            </#if>
                        </@field.password>
                    <#else>
                        <@field.password name="password" label=msg("password") forgotPassword=realm.resetPasswordAllowed autofocus=usernameHidden?? autocomplete="current-password">
                            <#if realm.rememberMe && !usernameHidden??>
                                <@field.checkbox name="rememberMe" label=msg("rememberMe") value=login.rememberMe?? />
                            </#if>
                        </@field.password>
                    </#if>

                    <input type="hidden" id="id-hidden-input" name="credentialId" <#if auth.selectedCredential?has_content>value="${auth.selectedCredential}"</#if>/>
                    <@buttons.loginButton />
                </form>
                <#if ssoLoginUrl??>
                    <div id="awgment-sso-nudge" class="awgment-sso-nudge" role="alert" hidden>
                        <p>${msg("awgmentSsoNudge")}</p>
                        <a id="awgment-sso-nudge-link" class="${properties.kcButtonClass!} ${properties.kcButtonPrimaryClass!} ${properties.kcButtonBlockClass!}" href="${ssoLoginUrl}">${msg("awgmentSsoNudgeButton")}</a>
                    </div>
                </#if>
            </#if>
            </div>
        </div>
        <@passkeys.conditionalUIData />
    <#elseif section = "socialProviders" >
        <#-- the company IdP is already the first button; list only the other providers here -->
        <#assign brand = awgmentBrand!{}>
        <#if realm.password && social.providers?? && social.providers?has_content>
            <#assign otherIdps = social.providers?filter(p -> !(brand.ssoIdpAlias?? && p.alias == brand.ssoIdpAlias))>
            <#if otherIdps?has_content>
                <@identityProviders.show social={"providers": otherIdps}/>
            </#if>
        </#if>
    <#elseif section = "info" >
        <#if realm.password && realm.registrationAllowed && !registrationDisabled??>
            <div id="kc-registration-container">
                <div id="kc-registration">
                    <span>${msg("noAccount")} <a href="${url.registrationUrl}">${msg("doRegister")}</a></span>
                </div>
            </div>
        </#if>
    </#if>

</@layout.registrationLayout>
