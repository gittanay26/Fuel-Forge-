import html
import requests
import streamlit as st

BREVO_URL = "https://api.brevo.com/v3/smtp/email"


def send_email(to_email, subject, html_content):
    try:
        api_key = st.secrets["BREVO_API_KEY"]
        sender_email = st.secrets["BREVO_SENDER_EMAIL"]
        sender_name = st.secrets.get("BREVO_SENDER_NAME", "FUEL FORGE")

        payload = {
            "sender": {"name": sender_name, "email": sender_email},
            "to": [{"email": to_email}],
            "subject": subject,
            "htmlContent": html_content,
        }
        headers = {
            "accept": "application/json",
            "api-key": api_key,
            "content-type": "application/json",
        }
        response = requests.post(
            BREVO_URL, json=payload, headers=headers, timeout=20
        )
        if response.status_code in (200, 201, 202):
            return True, "Email accepted by Brevo."
        return False, f"Brevo error {response.status_code}: {response.text[:500]}"
    except requests.RequestException:
        return False, "Could not connect to Brevo."
    except Exception:
        return False, "Check your Brevo configuration."


def send_verification_email(to_email, verification_code):
    safe_code = html.escape(str(verification_code))
    content = f"""
    <div style="font-family:Arial;background:#111;color:white;padding:30px;border-radius:12px;">
      <h1 style="color:#ff681f;">FUEL FORGE</h1>
      <h2>Verify your email</h2>
      <p>Your verification code is:</p>
      <h1 style="color:#ff8738;letter-spacing:8px;">{safe_code}</h1>
      <p>This code expires in 10 minutes and can only be used once.</p>
      <p>If you did not request this, ignore this email.</p>
    </div>
    """
    return send_email(to_email, "FUEL FORGE - Email Verification", content)


def send_password_reset_email(to_email, reset_url):
    safe_url = html.escape(str(reset_url), quote=True)
    content = f"""
    <div style="font-family:Arial;background:#111;color:white;padding:30px;border-radius:12px;">
      <h1 style="color:#ff681f;">FUEL FORGE</h1>
      <h2>Password Reset Request</h2>
      <p>Click below to reset your password.</p>
      <a href="{safe_url}" style="background:#ff681f;color:white;padding:14px 22px;text-decoration:none;border-radius:8px;">
        RESET PASSWORD
      </a>
      <p>This link expires in 30 minutes and can only be used once.</p>
      <p>If you did not request this, ignore this email.</p>
    </div>
    """
    return send_email(to_email, "FUEL FORGE - Password Reset", content)


def send_username_recovery_email(to_email, username):
    safe_username = html.escape(str(username))
    content = f"""
    <div style="font-family:Arial;background:#111;color:white;padding:30px;border-radius:12px;">
      <h1 style="color:#ff681f;">FUEL FORGE</h1>
      <h2>Username recovery</h2>
      <p>Your FUEL FORGE username is:</p>
      <h2 style="color:#ff8738;">{safe_username}</h2>
      <p>If you did not request this, you can ignore this email.</p>
    </div>
    """
    return send_email(to_email, "FUEL FORGE - Username Recovery", content)


def send_test_email(to_email):
    content = """
    <div style="font-family:Arial;background:#111;color:white;padding:30px;border-radius:12px;">
      <h1 style="color:#ff681f;">FUEL FORGE</h1>
      <h2>Email connection test!</h2>
      <p>Your email service is responding.</p>
      <p>Train Smarter. Play Stronger.</p>
    </div>
    """
    return send_email(to_email, "FUEL FORGE - Email Connection Test", content)
