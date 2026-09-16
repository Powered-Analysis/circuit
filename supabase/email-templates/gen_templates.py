#!/usr/bin/env python3
"""Generate Circuit-voiced Supabase auth email templates.

Emits one standalone .html per template (dashboard-paste / preview) plus
auth_config_payload.json (the Management API PATCH body: subjects + contents).

Usage:
  uv run gen_templates.py --logo-url URL [--expiry "1 hour"] [--out DIR]

Go-template tokens like {{ .ConfirmationURL }} are passed through verbatim.
"""
import argparse
import json
import pathlib

# ---- Brand tokens (from refs/design_guidelines.pdf + the app's slate scale) ----
TEAL = "#009299"          # brand mark / accent (only saturated color)
INK = "#0f172a"           # slate-900  headings, button fill
BODY = "#334155"          # slate-700  prose
MUTED = "#64748b"         # slate-500  asides, fallback text
FAINT = "#94a3b8"         # slate-400  footer
BORDER = "#e2e8f0"        # slate-200  hairlines
CARD = "#ffffff"
CANVAS = "#f1f5f9"        # slate-100  outer ground
WELL = "#f8fafc"          # slate-50   code well

SANS = "'Figtree',-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif"
SERIF = "'Newsreader',Georgia,'Times New Roman',serif"
MONO = "'IBM Plex Mono',ui-monospace,SFMono-Regular,Menlo,Consolas,monospace"

SHELL = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light">
<meta name="supported-color-schemes" content="light">
<title>__TITLE__</title>
<style>
  @import url('https://fonts.googleapis.com/css2?family=Figtree:wght@400;500;600;700&family=Newsreader:opsz,wght@6..72,400;6..72,500&family=IBM+Plex+Mono:wght@400;500&display=swap');
  body{margin:0;padding:0;background:__CANVAS__;-webkit-text-size-adjust:100%;}
  .btn:hover{opacity:0.92;}
  @media (max-width:600px){ .card{padding:28px 22px !important;} }
</style>
</head>
<body style="margin:0;padding:0;background:__CANVAS__;">
<div style="display:none;max-height:0;overflow:hidden;opacity:0;color:__CANVAS__;">__PREHEADER__</div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:__CANVAS__;">
<tr><td align="center" style="padding:32px 16px;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:512px;width:100%;">
<tr><td style="padding:0 4px 20px;">
<img src="__LOGO_URL__" alt="Circuit" width="150" style="display:block;border:0;outline:none;text-decoration:none;width:150px;max-width:150px;height:auto;">
</td></tr>
<tr><td class="card" style="background:__CARD__;border:1px solid __BORDER__;border-radius:14px;padding:36px 34px;">
<div style="width:32px;height:3px;background:__TEAL__;border-radius:2px;margin:0 0 22px;font-size:0;line-height:0;">&nbsp;</div>
<h1 style="margin:0 0 14px;font-family:__SANS__;font-size:22px;line-height:1.3;font-weight:600;color:__INK__;letter-spacing:-0.01em;">__HEADING__</h1>
__BODY_HTML__
__MIDDLE__
__SECURITY__
</td></tr>
<tr><td style="padding:22px 8px 0;">
<p style="margin:0;font-family:__SANS__;font-size:12px;line-height:1.6;color:__FAINT__;">Circuit &mdash; a skeptical reviewer for AI-generated analysis. This message was sent automatically; you can&rsquo;t reply to it.</p>
</td></tr>
</table>
</td></tr>
</table>
</body>
</html>
"""


def p(text):
    return (f'<p style="margin:0 0 14px;font-family:{SERIF};font-size:16px;'
            f'line-height:1.6;color:{BODY};">{text}</p>')


def button(label, url):
    return (
        '<table role="presentation" border="0" cellspacing="0" cellpadding="0" style="margin:26px 0 2px;">'
        f'<tr><td align="center" style="border-radius:8px;background:{INK};">'
        f'<a class="btn" href="{url}" target="_blank" '
        f'style="background:{INK};border:1px solid {INK};border-radius:8px;color:#ffffff;'
        f'display:inline-block;font-family:{SANS};font-size:15px;font-weight:600;line-height:20px;'
        f'padding:12px 26px;text-decoration:none;">{label}</a>'
        '</td></tr></table>'
    )


def fallback(url, expiry):
    return (
        f'<p style="margin:20px 0 0;font-family:{SANS};font-size:13px;line-height:1.5;color:{MUTED};">'
        f'This link works once and expires in {expiry}. If the button doesn&rsquo;t work, paste this into your browser:</p>'
        f'<p style="margin:6px 0 0;font-family:{MONO};font-size:12px;line-height:1.5;word-break:break-all;">'
        f'<a href="{url}" style="color:{TEAL};text-decoration:underline;">{url}</a></p>'
    )


def code_block(token):
    return (
        f'<div style="margin:24px 0 4px;padding:16px 20px;background:{WELL};border:1px solid {BORDER};'
        f'border-radius:10px;text-align:center;font-family:{MONO};font-size:30px;font-weight:500;'
        f'letter-spacing:0.32em;text-indent:0.32em;color:{INK};">{token}</div>'
    )


def security(text):
    return (f'<p style="margin:22px 0 0;font-family:{SERIF};font-size:14px;'
            f'line-height:1.6;color:{MUTED};">{text}</p>')


def security_box(text):
    # Calm teal-accented callout for security notifications (never alarm-red).
    return (
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="margin:24px 0 2px;"><tr>'
        f'<td style="background:{WELL};border:1px solid {BORDER};border-left:3px solid {TEAL};'
        f'border-radius:8px;padding:14px 16px;font-family:{SERIF};font-size:14px;line-height:1.6;'
        f'color:{BODY};">{text}</td></tr></table>'
    )


# Security-notification emails: no link, no button — they inform, then say what to
# do if it wasn't you. (key, subject, heading, body, if-this-wasn't-you note)
NOTIFS = [
    ("password_changed_notification",
     "Your Circuit password was changed",
     "Your password was changed",
     "The password for your Circuit account ({{ .Email }}) was just changed. If that was you, "
     "nothing more is needed.",
     "If you didn&rsquo;t change it, reset your password from the sign-in page right away to lock the account."),
    ("email_changed_notification",
     "Your Circuit email address was changed",
     "Your email address was changed",
     "The email on your Circuit account was changed from {{ .OldEmail }} to {{ .Email }}. "
     "Signing in now uses the new address.",
     "If you didn&rsquo;t make this change, reset your password from the sign-in page right away."),
    ("phone_changed_notification",
     "Your Circuit phone number was changed",
     "Your phone number was changed",
     "The phone number on your Circuit account was changed from {{ .OldPhone }} to {{ .Phone }}.",
     "If you didn&rsquo;t make this change, reset your password from the sign-in page right away."),
    ("identity_linked_notification",
     "A sign-in method was linked to your Circuit account",
     "A new sign-in method was linked",
     "{{ .Provider }} was linked to your Circuit account ({{ .Email }}). You can now use it to sign in.",
     "If you didn&rsquo;t link this, reset your password from the sign-in page and remove the method in your account settings."),
    ("identity_unlinked_notification",
     "A sign-in method was removed from your Circuit account",
     "A sign-in method was removed",
     "{{ .Provider }} was removed from your Circuit account ({{ .Email }}). You can no longer use it to sign in.",
     "If you didn&rsquo;t remove this, reset your password from the sign-in page right away."),
    ("mfa_factor_enrolled_notification",
     "A verification method was added to your Circuit account",
     "A verification method was added",
     "A new {{ .FactorType }} verification method was added to your Circuit account. You&rsquo;ll use "
     "it as a second step when you sign in.",
     "If you didn&rsquo;t add this, reset your password from the sign-in page and remove the method in your account settings."),
    ("mfa_factor_unenrolled_notification",
     "A verification method was removed from your Circuit account",
     "A verification method was removed",
     "A {{ .FactorType }} verification method was removed from your Circuit account.",
     "If you didn&rsquo;t remove this, reset your password from the sign-in page right away."),
]


CONFIRM_URL = "{{ .ConfirmationURL }}"


def link_middle(label, expiry):
    return button(label, CONFIRM_URL) + fallback(CONFIRM_URL, expiry)


def templates(expiry):
    t = {
        "confirmation": {
            "subject": "Confirm your email to finish setting up Circuit",
            "preheader": "One step left before your account is ready.",
            "heading": "Confirm your email address",
            "body": p("You&rsquo;re almost ready to use Circuit. Confirm this is your email address and your "
                      "account is set up &mdash; then you can submit your first analysis for a second read."),
            "middle": link_middle("Confirm email address", expiry),
            "security": security("If you didn&rsquo;t create a Circuit account, you can ignore this email. "
                                 "Nothing will be set up."),
        },
        "recovery": {
            "subject": "Reset your Circuit password",
            "preheader": "Choose a new password for your account.",
            "heading": "Reset your password",
            "body": p("Someone asked to reset the password for the Circuit account tied to this address. "
                      "Choose a new one below. Your current password keeps working until you do."),
            "middle": link_middle("Reset password", expiry),
            "security": security("If you didn&rsquo;t ask for this, you can ignore this email. Your password "
                                 "won&rsquo;t change until you set a new one."),
        },
        "magic_link": {
            "subject": "Your sign-in link for Circuit",
            "preheader": "A one-time link to sign in.",
            "heading": "Sign in to Circuit",
            "body": p("Use the link below to sign in to Circuit. It works once, and only from this email."),
            "middle": link_middle("Sign in to Circuit", expiry),
            "security": security("If you didn&rsquo;t ask to sign in, you can ignore this email. The link "
                                 "won&rsquo;t do anything on its own."),
        },
        "email_change": {
            "subject": "Confirm your new email address",
            "preheader": "Confirm the change to keep signing in.",
            "heading": "Confirm your new email address",
            "body": p("A request was made to change the email on your Circuit account from "
                      "{{ .Email }} to {{ .NewEmail }}. Confirm below to make {{ .NewEmail }} "
                      "your new sign-in address."),
            "middle": link_middle("Confirm new email", expiry),
            "security": security("If you didn&rsquo;t ask for this, you can ignore this email. Your address "
                                 "stays as it is."),
        },
        "invite": {
            "subject": "You&rsquo;re invited to Circuit",
            "preheader": "Set up your account to take a look.",
            "heading": "You&rsquo;ve been invited to Circuit",
            "body": p("You&rsquo;ve been invited to Circuit &mdash; a skeptical second read of AI-generated "
                      "analysis, for the person who has to act on it. Set up your account to take a look."),
            "middle": link_middle("Accept invitation", expiry),
            "security": security("If you weren&rsquo;t expecting this invitation, you can ignore this email."),
        },
        "reauthentication": {
            "subject": "Your Circuit verification code",
            "preheader": "Enter this code to confirm it&rsquo;s you.",
            "heading": "Confirm it&rsquo;s you",
            "body": p("Enter this code in Circuit to confirm a sensitive change to your account:"),
            "middle": code_block("{{ .Token }}"),
            "security": security("This code expires shortly. If you didn&rsquo;t start a change, you can ignore "
                                 "this email &mdash; nothing will happen."),
        },
    }
    for key, subj, head, body_txt, sec in NOTIFS:
        t[key] = {"subject": subj, "preheader": head + ".", "heading": head,
                  "body": p(body_txt), "middle": "", "security": security_box(sec)}
    return t


def render(t, logo_url):
    return (SHELL
            .replace("__TITLE__", t["subject"])
            .replace("__PREHEADER__", t["preheader"])
            .replace("__LOGO_URL__", logo_url)
            .replace("__HEADING__", t["heading"])
            .replace("__BODY_HTML__", t["body"])
            .replace("__MIDDLE__", t["middle"])
            .replace("__SECURITY__", t["security"])
            .replace("__CANVAS__", CANVAS).replace("__CARD__", CARD)
            .replace("__BORDER__", BORDER).replace("__TEAL__", TEAL)
            .replace("__INK__", INK).replace("__FAINT__", FAINT)
            .replace("__SANS__", SANS))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--logo-url", required=True)
    ap.add_argument("--expiry", default="1 hour")
    ap.add_argument("--out", default="templates")
    args = ap.parse_args()

    out = pathlib.Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    tpls = templates(args.expiry)
    payload = {}
    for key, t in tpls.items():
        html = render(t, args.logo_url)
        (out / f"{key}.html").write_text(html, encoding="utf-8")
        payload[f"mailer_subjects_{key}"] = t["subject"].replace("&rsquo;", "’")
        payload[f"mailer_templates_{key}_content"] = html
    (out / "auth_config_payload.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Wrote {len(tpls)} templates + auth_config_payload.json to {out}/")


if __name__ == "__main__":
    main()
