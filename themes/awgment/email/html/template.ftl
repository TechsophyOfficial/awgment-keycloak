<#macro emailLayout>
<!DOCTYPE html>
<html lang="${(locale.currentLanguageTag)!'en'}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
</head>
<body style="margin:0;padding:0;background-color:#f5f5fa;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background-color:#f5f5fa;padding:24px 0;">
  <tr><td align="center">
    <table role="presentation" width="560" cellpadding="0" cellspacing="0" style="max-width:560px;width:100%;background-color:#ffffff;border-radius:8px;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;color:#1f2040;">
      <tr><td style="padding:24px 32px;border-bottom:3px solid #404268;font-size:20px;font-weight:600;color:#404268;">Awgment</td></tr>
      <tr><td style="padding:32px;font-size:15px;line-height:1.6;"><#nested></td></tr>
      <tr><td style="padding:16px 32px 24px 32px;font-size:12px;color:#6b6c8a;border-top:1px solid #e4e4f0;">${msg("awgmentEmailFooter")}</td></tr>
    </table>
  </td></tr>
</table>
</body>
</html>
</#macro>
