"""Shared email layout and patient account invitations."""
import os
import json
from html import escape
from urllib.parse import urlencode, urlsplit
from urllib.request import Request

from config import PUBLIC_APP_URL


def sendgrid_request(api_key, sender, recipient, subject, plain, html):
    content = [{"type": "text/plain", "value": plain}]
    if html:
        content.append({"type": "text/html", "value": html})
    return Request(
        "https://api.sendgrid.com/v3/mail/send",
        data=json.dumps({
            "personalizations": [{"to": [{"email": recipient}]}],
            "from": {"email": sender},
            "subject": subject,
            "content": content,
            "tracking_settings": {
                "click_tracking": {"enable": False, "enable_text": False},
                "open_tracking": {"enable": False},
            },
        }).encode("utf-8"),
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        method="POST",
    )


def https_url(value):
    value = str(value or "").strip()
    if any(ord(char) < 32 for char in value):
        return ""
    try:
        parsed = urlsplit(value)
    except ValueError:
        return ""
    return value if parsed.scheme == "https" and parsed.hostname and not parsed.username and not parsed.password else ""


def onboarding_settings():
    return {"download_url": https_url(os.getenv("PATIENT_APP_DOWNLOAD_URL"))}


def patient_email_button(label, link):
    return f'''<table role="presentation" cellspacing="0" cellpadding="0" style="margin:24px 0"><tr><td bgcolor="#237d68" style="border-radius:12px"><a href="{escape(link, quote=True)}" style="display:inline-block;padding:16px 24px;color:#ffffff;text-decoration:none;font-weight:bold">{escape(label)} &rarr;</a></td></tr></table>'''


def patient_email_card(subject, eyebrow, heading, intro, content_html, footer_html):
    return f'''<!doctype html><html lang="en"><head><meta name="viewport" content="width=device-width,initial-scale=1"><title>{escape(subject)}</title></head>
<body style="margin:0;background:#eff7f3;color:#233c35;font-family:Arial,Helvetica,sans-serif">
<table role="presentation" width="100%" cellspacing="0" cellpadding="0" bgcolor="#eff7f3"><tr><td align="center" style="padding:32px 16px">
<table role="presentation" width="560" cellspacing="0" cellpadding="0" style="width:100%;max-width:560px"><tr><td style="padding:0 8px 24px;font-size:28px;font-weight:bold;color:#237d68">netra<span style="font-weight:normal">screen</span><div style="font-size:11px;letter-spacing:2px;margin-top:8px">YOUR PATIENT COMPANION</div></td></tr>
<tr><td bgcolor="#ffffff" style="padding:32px 24px;background:#ffffff;border:1px solid #dbeae1;border-radius:24px">
<p style="margin:0 0 12px;color:#237d68;font-size:12px;letter-spacing:1px">{escape(eyebrow)}</p>
<h1 style="font-size:28px;line-height:1.2;margin:0 0 16px">{escape(heading)}</h1><p style="line-height:1.6">{escape(intro)}</p>
{content_html}
</td></tr><tr><td style="padding:20px 8px;font-size:12px;line-height:1.7;color:#526960">{footer_html}</td></tr></table></td></tr></table></body></html>'''


def build_patient_mail(raw, kind):
    content = {
        "activation": (
            "Welcome to Netra-Screen — activate your account", "Your care, in one place.",
            "Your clinic has invited you to the Netra-Screen patient app.", "Activate my account", "24 hours",
            ["Install the Netra-Screen Android app using the trusted link supplied by your clinic.",
             "On your Android phone, open this email and tap the button below. Choose Open Netra-Screen on the setup page.",
             "Choose a password of at least 12 characters, then sign in with this email address and your new password.",
             "Open Eye health to see your reviewed screening and doctor-approved care plan."],
        ),
        "claim": (
            "Link your Netra-Screen screening", "A new screening to link.",
            "Your clinic has invited you to link a reviewed screening to your existing patient account.", "Link my screening", "1 hour",
            ["Open the Netra-Screen Android app and sign in with the same email address that received this invitation.",
             "On that phone, return to this email and tap the button below, then choose Open Netra-Screen.",
             "Open Eye health and refresh to see the linked screening and doctor-approved care plan."],
        ),
        "reset": (
            "Reset your Netra-Screen password", "Let’s get you signed in.",
            "We received a request to reset your patient-app password.", "Reset my password", "1 hour",
            ["On the Android phone with Netra-Screen installed, tap the button below, then choose Open Netra-Screen.",
             "Choose a new password of at least 12 characters.",
             "Sign in to the app with this email address and your new password."],
        ),
    }
    subject, heading, intro, button, expiry, steps = content[kind]
    guide = https_url(os.getenv("PATIENT_ONBOARDING_URL")) or https_url(f"{PUBLIC_APP_URL.rstrip('/')}/patient/start")
    app_link = f"netrascreen://patient/{kind}?{urlencode({'token': raw})}"
    # A fragment keeps the secret out of ordinary HTTP request/access logs.
    link = f"{guide}#{urlencode({'action': kind, 'token': raw})}" if guide else app_link
    download = onboarding_settings()["download_url"]
    install = f"Install the Android app: {download}" if download else "Need the Android app? Ask your clinic for its trusted installation link."
    fallback = {
        "activation": "If the link does not open, select Have an invitation? Activate account in the app and paste the activation token shown below.",
        "claim": "If linking does not complete, sign in first and reopen this invitation. If the link has expired, ask your clinic for a new invitation.",
        "reset": "If the link does not open, select Forgot password? in the app and paste the reset token shown below. You can request a fresh reset email if this one expires.",
    }[kind]
    token_label = {"activation": "Activation token", "reset": "Reset token"}.get(kind)
    token_text = f"\n\n{token_label} (copy only the line below):\n{raw}" if token_label else ""
    token_html = f'''<table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="margin:0 0 20px;border:1px solid #c9dfd4;border-radius:12px;background:#f4faf6"><tr><td style="padding:16px">
<p style="margin:0 0 8px;font-size:14px;font-weight:bold">{escape(token_label)}</p>
<p style="margin:0 0 10px;font-size:13px;line-height:1.5">Copy only the token below and paste it into the Netra-Screen app.</p>
<div dir="ltr" lang="en" style="padding:12px;background:#ffffff;border:1px solid #dbeae1;border-radius:8px;color:#163d32;font-family:Consolas,Monaco,monospace;font-size:17px;line-height:1.5;overflow-wrap:anywhere;word-break:break-all;user-select:all;-webkit-user-select:all">{escape(raw)}</div>
</td></tr></table>''' if token_label else ""
    safety = f"This private link can be used once and expires in {expiry}. Do not forward this email or share its link or token."
    text = f"Netra-Screen\n\n{heading}\n{intro}\n\n" + "\n".join(f"{i}. {step}" for i, step in enumerate(steps, 1))
    text += f"\n\n{button}: {link}\n\n{fallback}{token_text}\n\n{install}\n\n{safety}\nIf you did not expect this email, ignore it and contact your clinic. No clinical report or password is included."
    rows = "".join(f'<tr><td style="vertical-align:top;padding:10px 12px 10px 0;color:#237d68;font-weight:bold">{i:02}</td><td style="padding:10px 0;line-height:1.6">{escape(step)}</td></tr>' for i, step in enumerate(steps, 1))
    install_html = f'<a href="{escape(download, quote=True)}" style="color:#237d68">Get the Android app</a>' if download else escape(install)
    content_html = f'''<h2 style="font-size:18px;margin-top:26px">{'New to Netra-Screen?' if kind == 'activation' else 'Your next steps'}</h2>
<table role="presentation" cellspacing="0" cellpadding="0">{rows}</table>
{patient_email_button(button, link)}
{token_html}
<p style="font-size:13px;color:#526960;line-height:1.6">{escape(safety)}</p>
<p style="border-top:1px solid #e2ece6;padding-top:20px;font-size:14px;line-height:1.6">{install_html}</p>
<p style="font-size:13px;line-height:1.6;overflow-wrap:anywhere"><strong>Button not working?</strong><br>{escape(fallback)}</p>
<p style="font-size:12px;line-height:1.6;word-break:break-all">Or copy this private link into your phone’s browser:<br><a href="{escape(link, quote=True)}" style="color:#237d68">{escape(link)}</a></p>'''
    footer = ("If you did not expect this email, ignore it and contact your clinic. No clinical report "
              "or password is included. Netra-Screen does not replace advice from your care team.")
    html = patient_email_card(subject, "LET’S GET STARTED", heading, intro, content_html, footer)
    return subject, text, html
