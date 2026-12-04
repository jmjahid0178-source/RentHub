"""
RentHub — Email Service

Sends transactional emails: verification, password reset, welcome.

In development: emails are logged to console (no SMTP needed).
In production: uses SMTP (Mailgun / SendGrid / any provider).

Email templates are inline HTML strings here.
A proper template engine (Jinja2) can be added if template complexity grows.
"""

from __future__ import annotations

import html as html_lib
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)


class EmailService:

    def __init__(self) -> None:
        self.from_email = settings.EMAIL_FROM
        self.from_name = settings.EMAIL_FROM_NAME
        self.smtp_host = settings.SMTP_HOST
        self.smtp_port = settings.SMTP_PORT
        self.smtp_user = settings.SMTP_USER
        self.smtp_password = settings.SMTP_PASSWORD
        self.use_tls = settings.SMTP_USE_TLS
        self.webhook_url = (settings.EMAIL_WEBHOOK_URL or "").strip()
        self.webhook_secret = (settings.EMAIL_WEBHOOK_SECRET or "").strip()

    # ─── Core Send ────────────────────────────────────────────────────────────

    async def _send_via_webhook(
        self, *, to_email: str, subject: str, html_body: str
    ) -> bool:
        """Send email via HTTPS webhook (e.g. Google Apps Script Web App on port 443)."""
        import httpx

        payload = {
            "secret": self.webhook_secret,
            "to_email": to_email,
            "from_name": self.from_name,
            "subject": subject,
            "html_body": html_body,
        }
        try:
            async with httpx.AsyncClient(timeout=15.0, follow_redirects=True) as client:
                resp = await client.post(self.webhook_url, json=payload)

            final_url = str(getattr(resp, "url", "") or "")
            if "accounts.google.com" in final_url:
                logger.error(
                    "email_webhook_auth_redirect",
                    to=to_email,
                    hint="Google Apps Script deployment must allow access to Anyone.",
                )
                return False

            if resp.status_code != 200:
                logger.error(
                    "email_webhook_failed",
                    to=to_email,
                    status=resp.status_code,
                )
                return False

            try:
                body = resp.json()
                if isinstance(body, dict) and body.get("ok") is False:
                    logger.error(
                        "email_webhook_rejected",
                        to=to_email,
                        error=body.get("error"),
                    )
                    return False
            except Exception:
                # Non-JSON 200 response from webhook still counts as accepted
                pass

            logger.info("email_sent_via_webhook", to=to_email, subject=subject)
            return True
        except Exception as exc:
            logger.error("email_webhook_error", to=to_email, error=str(exc))
            return False

    async def send(self, *, to_email: str, subject: str, html_body: str) -> bool:
        """Send an email. Returns True on success, False on failure."""
        if settings.is_development:
            logger.info(
                "email_dev_mode",
                to=to_email,
                subject=subject,
                body_preview=html_body[:200],
            )
            return True

        # Prefer HTTPS webhook when configured (works on Render Free Tier where SMTP ports are blocked)
        if self.webhook_url:
            return await self._send_via_webhook(
                to_email=to_email,
                subject=subject,
                html_body=html_body,
            )

        has_dummy_smtp = (
            not self.smtp_host
            or self.smtp_password == "your_smtp_password"
            or "yourdomain" in str(self.smtp_user)
        )
        if has_dummy_smtp:
            if settings.is_production:
                logger.error("email_not_configured_in_production", to=to_email)
                return False
            logger.info(
                "email_dev_mode",
                to=to_email,
                subject=subject,
                body_preview=html_body[:200],
            )
            return True

        try:
            msg = MIMEMultipart("alternative")
            msg["Subject"] = subject
            msg["From"] = f"{self.from_name} <{self.from_email}>"
            msg["To"] = to_email
            msg.attach(MIMEText(html_body, "html"))

            with smtplib.SMTP(self.smtp_host, self.smtp_port, timeout=12) as server:
                if self.use_tls:
                    server.starttls()
                if self.smtp_user and self.smtp_password:
                    server.login(self.smtp_user, self.smtp_password)
                server.sendmail(self.from_email, to_email, msg.as_string())

            logger.info("email_sent", to=to_email, subject=subject)
            return True
        except Exception as exc:
            logger.error("email_send_failed", to=to_email, error=str(exc))
            return False

    # ─── Email Templates ──────────────────────────────────────────────────────

    async def send_verification_email(
        self, *, to_email: str, first_name: str, token: str
    ) -> bool:
        verify_url = f"{settings.FRONTEND_URL}/verify-email?token={token}"

        html = f"""
        <!DOCTYPE html>
        <html>
        <body style="font-family: Inter, Arial, sans-serif; background:#f8fafc; margin:0; padding:40px 20px;">
          <div style="max-width:520px; margin:0 auto; background:white; border-radius:16px; overflow:hidden; box-shadow:0 4px 24px rgba(0,0,0,0.08);">
            <div style="background:linear-gradient(135deg,#1a3a8f,#2d4dd6); padding:32px; text-align:center;">
              <h1 style="color:white; font-size:28px; margin:0; font-weight:900;">RentHub</h1>
              <p style="color:rgba(255,255,255,0.8); margin:8px 0 0;">Verify Your Email</p>
            </div>
            <div style="padding:40px 32px;">
              <h2 style="color:#1e293b; font-size:22px; margin:0 0 16px;">Hi {first_name}! 👋</h2>
              <p style="color:#64748b; line-height:1.6; margin:0 0 24px;">
                Welcome to RentHub! Please verify your email address to activate your account
                and start renting or listing items.
              </p>
              <a href="{verify_url}"
                 style="display:inline-block; background:linear-gradient(135deg,#1a3a8f,#2d4dd6); color:white;
                        text-decoration:none; padding:14px 32px; border-radius:10px; font-weight:600;
                        font-size:16px; margin-bottom:24px;">
                Verify Email Address
              </a>
              <p style="color:#94a3b8; font-size:13px; margin:0;">
                This link expires in 24 hours. If you didn't create a RentHub account, you can safely ignore this email.
              </p>
            </div>
          </div>
        </body>
        </html>
        """
        return await self.send(
            to_email=to_email,
            subject="Verify your RentHub email address",
            html_body=html,
        )

    async def send_password_reset_email(
        self, *, to_email: str, first_name: str, token: str
    ) -> bool:
        reset_url = f"{settings.FRONTEND_URL}/reset-password?token={token}"

        html = f"""
        <!DOCTYPE html>
        <html>
        <body style="font-family: Inter, Arial, sans-serif; background:#f8fafc; margin:0; padding:40px 20px;">
          <div style="max-width:520px; margin:0 auto; background:white; border-radius:16px; overflow:hidden; box-shadow:0 4px 24px rgba(0,0,0,0.08);">
            <div style="background:linear-gradient(135deg,#1a3a8f,#2d4dd6); padding:32px; text-align:center;">
              <h1 style="color:white; font-size:28px; margin:0; font-weight:900;">RentHub</h1>
              <p style="color:rgba(255,255,255,0.8); margin:8px 0 0;">Password Reset</p>
            </div>
            <div style="padding:40px 32px;">
              <h2 style="color:#1e293b; font-size:22px; margin:0 0 16px;">Reset your password</h2>
              <p style="color:#64748b; line-height:1.6; margin:0 0 24px;">
                Hi {first_name}, we received a request to reset your RentHub password.
                Click the button below to choose a new password.
              </p>
              <a href="{reset_url}"
                 style="display:inline-block; background:linear-gradient(135deg,#1a3a8f,#2d4dd6); color:white;
                        text-decoration:none; padding:14px 32px; border-radius:10px; font-weight:600;
                        font-size:16px; margin-bottom:24px;">
                Reset Password
              </a>
              <p style="color:#94a3b8; font-size:13px; margin:0;">
                This link expires in 1 hour. If you didn't request a password reset, you can safely ignore this email.
                Your password will not be changed.
              </p>
            </div>
          </div>
        </body>
        </html>
        """
        return await self.send(
            to_email=to_email,
            subject="Reset your RentHub password",
            html_body=html,
        )

    async def send_welcome_email(self, *, to_email: str, first_name: str) -> bool:
        html = f"""
        <!DOCTYPE html>
        <html>
        <body style="font-family: Inter, Arial, sans-serif; background:#f8fafc; margin:0; padding:40px 20px;">
          <div style="max-width:520px; margin:0 auto; background:white; border-radius:16px; overflow:hidden; box-shadow:0 4px 24px rgba(0,0,0,0.08);">
            <div style="background:linear-gradient(135deg,#1a3a8f,#2d4dd6); padding:32px; text-align:center;">
              <h1 style="color:white; font-size:28px; margin:0; font-weight:900;">RentHub 🎉</h1>
            </div>
            <div style="padding:40px 32px;">
              <h2 style="color:#1e293b; font-size:22px; margin:0 0 16px;">Welcome to RentHub, {first_name}!</h2>
              <p style="color:#64748b; line-height:1.6; margin:0 0 24px;">
                Your email has been verified. You're all set to start renting or listing items on Bangladesh's
                most trusted rental marketplace.
              </p>
              <a href="{settings.FRONTEND_URL}/search"
                 style="display:inline-block; background:linear-gradient(135deg,#1a3a8f,#2d4dd6); color:white;
                        text-decoration:none; padding:14px 32px; border-radius:10px; font-weight:600; font-size:16px;">
                Browse Listings
              </a>
            </div>
          </div>
        </body>
        </html>
        """
        return await self.send(
            to_email=to_email,
            subject=f"Welcome to RentHub, {first_name}! 🎉",
            html_body=html,
        )

    async def send_identity_verification_rejected_email(
        self, *, to_email: str, first_name: str, reason: str
    ) -> bool:
        """Notify user by email when an identity verification request is rejected."""
        safe_name = html_lib.escape(first_name or "there")
        safe_reason = html_lib.escape(reason or "Submitted documents did not meet verification criteria.")
        retry_url = f"{settings.FRONTEND_URL}/verify-identity"

        html = f"""
        <!DOCTYPE html>
        <html>
        <body style="font-family: Inter, Arial, sans-serif; background:#f8fafc; margin:0; padding:40px 20px;">
          <div style="max-width:520px; margin:0 auto; background:white; border-radius:16px; overflow:hidden; box-shadow:0 4px 24px rgba(0,0,0,0.08);">
            <div style="background:linear-gradient(135deg,#dc2626,#b91c1c); padding:32px; text-align:center;">
              <h1 style="color:white; font-size:26px; margin:0; font-weight:900;">RentHub</h1>
              <p style="color:rgba(255,255,255,0.9); margin:8px 0 0;">Identity Verification Update</p>
            </div>
            <div style="padding:36px 32px;">
              <h2 style="color:#1e293b; font-size:20px; margin:0 0 14px;">Hi {safe_name},</h2>
              <p style="color:#475569; line-height:1.6; margin:0 0 18px;">
                Your identity verification request was reviewed by our team and could not be approved.
              </p>
              <div style="background:#fef2f2; border:1px solid #fecaca; border-radius:12px; padding:16px; margin:0 0 20px;">
                <p style="color:#991b1b; font-size:12px; font-weight:700; text-transform:uppercase; margin:0 0 6px;">
                  Reason Provided
                </p>
                <p style="color:#7f1d1d; font-size:14px; line-height:1.5; margin:0;">
                  {safe_reason}
                </p>
              </div>
              <p style="color:#64748b; font-size:14px; line-height:1.6; margin:0 0 24px;">
                For your privacy, all previously submitted NID photos, extracted details, and selfie videos have been removed from our database. Please submit a new verification starting from consent.
              </p>
              <a href="{retry_url}"
                 style="display:inline-block; background:linear-gradient(135deg,#4f46e5,#4338ca); color:white;
                        text-decoration:none; padding:14px 28px; border-radius:10px; font-weight:600;
                        font-size:15px;">
                Try Verification Again
              </a>
            </div>
          </div>
        </body>
        </html>
        """
        return await self.send(
            to_email=to_email,
            subject="Action Required: Your RentHub Identity Verification Was Rejected",
            html_body=html,
        )

    async def send_identity_verification_otp_email(
        self, *, to_email: str, first_name: str, code: str, expires_minutes: int = 10
    ) -> bool:
        """Send a 6-digit email verification code for Identity Verification Step 2."""
        safe_name = html_lib.escape(first_name or "there")
        safe_code = html_lib.escape(code)

        html = f"""
        <!DOCTYPE html>
        <html>
        <body style="font-family: Inter, Arial, sans-serif; background:#f8fafc; margin:0; padding:40px 20px;">
          <div style="max-width:520px; margin:0 auto; background:white; border-radius:16px; overflow:hidden; box-shadow:0 4px 24px rgba(0,0,0,0.08);">
            <div style="background:linear-gradient(135deg,#4f46e5,#2563eb); padding:32px; text-align:center;">
              <h1 style="color:white; font-size:26px; margin:0; font-weight:900;">RentHub</h1>
              <p style="color:rgba(255,255,255,0.9); margin:8px 0 0;">Identity Verification — Email Code</p>
            </div>
            <div style="padding:36px 32px;">
              <h2 style="color:#1e293b; font-size:20px; margin:0 0 14px;">Hi {safe_name},</h2>
              <p style="color:#475569; line-height:1.6; margin:0 0 20px;">
                Use the verification code below to confirm your email address in Step 2 of RentHub Identity Verification before uploading your NID card.
              </p>
              <div style="background:#eef2ff; border:1px solid #c7d2fe; border-radius:14px; padding:20px; text-align:center; margin:0 0 20px;">
                <p style="color:#4338ca; font-size:11px; font-weight:700; letter-spacing:2px; text-transform:uppercase; margin:0 0 8px;">
                  Your 6-Digit Code
                </p>
                <p style="color:#1e1b4b; font-size:32px; font-weight:900; letter-spacing:8px; margin:0; font-family:monospace;">
                  {safe_code}
                </p>
              </div>
              <p style="color:#64748b; font-size:13px; line-height:1.6; margin:0;">
                This code expires in {expires_minutes} minutes. If you did not request identity verification on RentHub, you can ignore this email.
              </p>
            </div>
          </div>
        </body>
        </html>
        """
        return await self.send(
            to_email=to_email,
            subject=f"Your RentHub Verification Code: {safe_code}",
            html_body=html,
        )
