"""
RentHub — Auth Service (Business Logic)

Orchestrates all authentication use cases:
  register()              — Create account, assign role, send verification email
  login()                 — Verify credentials, issue JWT + refresh token
  refresh_access_token()  — Validate refresh token from cookie, issue new access token
  logout()                — Revoke refresh token
  verify_email()          — Mark email as verified
  forgot_password()       — Generate reset token, send email
  reset_password()        — Verify token, set new password, revoke all refresh tokens
  change_password()       — Authenticated password change

The service layer coordinates:
  - UserRepository (data access)
  - RoleRepository (RBAC lookup)
  - EmailService (notifications)
  - JWT / password utilities
"""

from __future__ import annotations

import secrets
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.jwt import (
    REFRESH_COOKIE_PARAMS,
    create_access_token,
    create_refresh_token,
    get_refresh_token_expires_at,
)
from app.auth.password import hash_password, is_password_strong, verify_password
from app.core.config import settings
from app.core.exceptions import (
    AccountNotFoundException,
    BadRequestException,
    ConflictException,
    InvalidTokenException,
    MaintenanceModeException,
    NotFoundException,
    TokenExpiredException,
    UnauthorizedException,
    WrongPasswordException,
)
from app.core.logging import get_logger
from app.models.user import RefreshToken, User
from app.repositories.role import RoleRepository
from app.repositories.user import UserRepository
from app.schemas.auth import (
    FacebookAuthRequest,
    GoogleAuthRequest,
    LoginResponse,
    RegisterRequest,
    TokenResponse,
    UserResponse,
)
from app.services.email import EmailService

logger = get_logger(__name__)


class AuthService:

    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.user_repo = UserRepository(db)
        self.role_repo = RoleRepository(db)
        self.email_svc = EmailService()

    # ─── Register ─────────────────────────────────────────────────────────────

    async def register(self, data: RegisterRequest, request: Request) -> UserResponse:
        """
        Create a new user account.

        Steps:
        1. Check email uniqueness
        2. Validate password strength
        3. Create user with hashed password
        4. Assign requested role
        5. Generate & store email verification token
        6. Send verification email (non-blocking failure)
        """
        # 1. Email uniqueness
        if await self.user_repo.email_exists(data.email):
            raise ConflictException("An account with this email address already exists.")

        # 2. Password strength
        is_strong, error_msg = is_password_strong(data.password)
        if not is_strong:
            raise BadRequestException(error_msg)

        # 3. Fetch role
        role = await self.role_repo.get_by_name(data.role)

        # 4. Create user
        verification_token = str(uuid.uuid4())
        user = User(
            email=data.email,
            password_hash=hash_password(data.password),
            first_name=data.first_name,
            last_name=data.last_name,
            phone=data.phone,
            is_email_verified=True,  # Bypass email verification for now
            email_verification_token=verification_token,
            email_verification_expires_at=datetime.now(timezone.utc) + timedelta(hours=24),
            roles=[role] if role else [],
        )
        self.db.add(user)
        await self.db.flush()

        # 5. Reload with relationships
        await self.db.refresh(user)

        # 6. Send verification email (don't fail registration if email fails)
        try:
            await self.email_svc.send_verification_email(
                to_email=user.email,
                first_name=user.first_name,
                token=verification_token,
            )
        except Exception as exc:
            logger.warning("verification_email_failed", user_id=str(user.id), error=str(exc))

        logger.info("user_registered", user_id=str(user.id), role=data.role)
        return UserResponse.model_validate(user)

    async def _check_maintenance_mode(self, user: User) -> None:
        """
        When Platform Maintenance Mode is active:
        - Only Administrators are allowed to log in.
        - Customers and Owners are strictly blocked with MaintenanceModeException.
        """
        is_admin = (
            user.is_admin
            or user.primary_role == "admin"
            or (user.role_names and "admin" in user.role_names)
        )
        if is_admin:
            return

        import json
        from sqlalchemy import select
        from app.models.system_setting import SystemSetting

        setting = await self.db.scalar(select(SystemSetting).where(SystemSetting.key == "maintenance_mode"))
        is_maintenance = False
        if setting:
            try:
                is_maintenance = bool(json.loads(setting.value))
            except Exception:
                is_maintenance = str(setting.value).lower() in ("true", "1")
        else:
            from app.api.v1.endpoints.cms import CURRENT_SYSTEM_SETTINGS
            is_maintenance = bool(CURRENT_SYSTEM_SETTINGS.get("maintenance_mode", False))

        if is_maintenance:
            notice_setting = await self.db.scalar(select(SystemSetting).where(SystemSetting.key == "maintenance_notice"))
            notice_msg = "Platform is undergoing scheduled database maintenance. We will be back online shortly."
            if notice_setting:
                try:
                    notice_msg = json.loads(notice_setting.value)
                except Exception:
                    notice_msg = str(notice_setting.value)

            logger.warning(
                "maintenance_mode_login_blocked",
                user_id=str(user.id),
                email=user.email,
                role=user.primary_role,
            )
            raise MaintenanceModeException(message=notice_msg)

    # ─── Login ────────────────────────────────────────────────────────────────

    async def login(self, email: str, password: str, request: Request) -> tuple[LoginResponse, str]:
        """
        Authenticate user and return tokens.

        Returns: (LoginResponse, raw_refresh_token)
        The caller is responsible for setting the refresh token as an httpOnly cookie.
        """
        user = await self.user_repo.get_by_email(email)

        if user is None:
            raise AccountNotFoundException()

        if not verify_password(password, user.password_hash):
            raise WrongPasswordException()

        if not user.is_active:
            raise UnauthorizedException("Your account has been suspended. Please contact support.")

        # Platform Maintenance Mode gate: only administrators can log in
        await self._check_maintenance_mode(user)

        # Update last login
        user.last_login_at = datetime.now(timezone.utc)
        self.db.add(user)

        # Create tokens
        access_token = create_access_token(
            user_id=user.id,
            role=user.primary_role,
            permissions=user.permission_names,
        )
        raw_refresh = create_refresh_token()
        token_hash = RefreshToken.hash_token(raw_refresh)

        await self.user_repo.create_refresh_token(
            user_id=user.id,
            token_hash=token_hash,
            expires_at=get_refresh_token_expires_at(),
            user_agent=request.headers.get("user-agent", "")[:500],
            ip_address=request.client.host if request.client else None,
        )

        await self.db.flush()

        logger.info("user_logged_in", user_id=str(user.id))

        token_response = TokenResponse(
            access_token=access_token,
            expires_in=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        )
        login_response = LoginResponse(
            token=token_response,
            user=UserResponse.model_validate(user),
        )
        return login_response, raw_refresh

    # ─── Google Auth (Login or Register) ──────────────────────────────────────

    @staticmethod
    def _extract_verified_google_profile(
        payload: dict,
    ) -> tuple[str, str | None, str | None, str | None]:
        """Validate email verification and normalize profile fields from a Google response."""
        email_verified = payload.get("email_verified")
        if str(email_verified).lower() != "true":
            raise UnauthorizedException("Your Google account email is not verified.")

        verified_email = (payload.get("email") or "").strip().lower()
        if not verified_email:
            raise UnauthorizedException("Could not retrieve email from Google account.")

        full_name = (payload.get("name") or "").strip()
        parts = full_name.split()
        first_name = (payload.get("given_name") or (parts[0] if parts else "")).strip() or None
        last_name = (
            payload.get("family_name") or (" ".join(parts[1:]) if len(parts) > 1 else "")
        ).strip() or None
        avatar_url = (payload.get("picture") or "").strip() or None
        return verified_email, first_name, last_name, avatar_url

    async def _verify_google_identity(
        self, data: GoogleAuthRequest
    ) -> tuple[str, str | None, str | None, str | None]:
        """
        Verify a Google ID token (`credential`) or OAuth2 `access_token` with Google.

        Unverified email-only payloads are always rejected to prevent account impersonation.
        """
        import httpx

        expected_client_id = (settings.GOOGLE_CLIENT_ID or "").strip()

        if data.credential:
            try:
                async with httpx.AsyncClient(timeout=8.0) as client:
                    resp = await client.get(
                        "https://oauth2.googleapis.com/tokeninfo",
                        params={"id_token": data.credential},
                    )
            except Exception as exc:
                logger.warning("google_token_verify_error", error=str(exc))
                raise UnauthorizedException(
                    "Could not verify Google sign-in token. Please try again."
                )

            if resp.status_code != 200:
                logger.warning("google_tokeninfo_failed", status=resp.status_code)
                raise UnauthorizedException(
                    "Invalid or expired Google credential. Please sign in with Google again."
                )

            payload = resp.json()
            if expected_client_id and payload.get("aud") != expected_client_id:
                logger.warning("google_audience_mismatch", aud=payload.get("aud"))
                raise UnauthorizedException("Google sign-in client mismatch.")

            return self._extract_verified_google_profile(payload)

        if data.access_token:
            try:
                async with httpx.AsyncClient(timeout=8.0) as client:
                    if expected_client_id:
                        tok_resp = await client.get(
                            "https://oauth2.googleapis.com/tokeninfo",
                            params={"access_token": data.access_token},
                        )
                        if tok_resp.status_code != 200:
                            logger.warning(
                                "google_access_tokeninfo_failed", status=tok_resp.status_code
                            )
                            raise UnauthorizedException(
                                "Invalid or expired Google authorization. Please try again."
                            )
                        tok_info = tok_resp.json()
                        token_aud = tok_info.get("aud") or tok_info.get("azp")
                        if token_aud != expected_client_id:
                            logger.warning("google_access_token_aud_mismatch", aud=token_aud)
                            raise UnauthorizedException("Google sign-in client mismatch.")

                    profile_resp = await client.get(
                        "https://www.googleapis.com/oauth2/v3/userinfo",
                        headers={"Authorization": f"Bearer {data.access_token}"},
                    )
            except UnauthorizedException:
                raise
            except Exception as exc:
                logger.warning("google_userinfo_error", error=str(exc))
                raise UnauthorizedException(
                    "Could not verify Google authorization. Please try again."
                )

            if profile_resp.status_code != 200:
                logger.warning("google_userinfo_failed", status=profile_resp.status_code)
                raise UnauthorizedException(
                    "Google session expired or was revoked. Please sign in again."
                )

            return self._extract_verified_google_profile(profile_resp.json())

        raise UnauthorizedException(
            "Google authentication requires a verified Google sign-in token."
        )

    async def google_auth(
        self, data: GoogleAuthRequest, request: Request
    ) -> tuple[LoginResponse, str]:
        """
        Authenticate or register a user via verified Google OAuth.

        Supports:
        - Google ID Token (`credential`) from Google Identity Services
        - Google OAuth2 Access Token (`access_token`) from Google account chooser
        """
        email, first_name, last_name, avatar_url = await self._verify_google_identity(data)

        # 2. Check if user already exists
        user = await self.user_repo.get_by_email(email)

        if user:
            if not user.is_active:
                raise UnauthorizedException("Your account has been suspended. Please contact support.")

            # Update profile info if missing
            if avatar_url and not user.avatar_url:
                user.avatar_url = avatar_url
            if not user.is_email_verified:
                user.is_email_verified = True
            
            user.last_login_at = datetime.now(timezone.utc)
            self.db.add(user)
            logger.info("google_user_logged_in", user_id=str(user.id), email=email)
        else:
            # 3. Register new user seamlessly with Google profile
            role_name = data.role if data.role in ("customer", "owner") else "customer"
            role = await self.role_repo.get_by_name(role_name)
            
            clean_first_name = (first_name or email.split("@")[0].capitalize() or "Google").strip()
            clean_last_name = (last_name or "User").strip()

            user = User(
                email=email,
                password_hash=hash_password(secrets.token_urlsafe(32)),
                first_name=clean_first_name,
                last_name=clean_last_name,
                avatar_url=avatar_url,
                is_email_verified=True,
                identity_verification_status="NOT_STARTED",
                roles=[role] if role else [],
            )
            self.db.add(user)
            await self.db.flush()
            await self.db.refresh(user)
            logger.info("google_user_created", user_id=str(user.id), email=email, role=role_name)

        # Platform Maintenance Mode gate: only administrators can log in
        await self._check_maintenance_mode(user)

        # 4. Issue access and refresh tokens
        access_token = create_access_token(
            user_id=user.id,
            role=user.primary_role,
            permissions=user.permission_names,
        )
        raw_refresh = create_refresh_token()
        token_hash = RefreshToken.hash_token(raw_refresh)

        await self.user_repo.create_refresh_token(
            user_id=user.id,
            token_hash=token_hash,
            expires_at=get_refresh_token_expires_at(),
            user_agent=request.headers.get("user-agent", "")[:500],
            ip_address=request.client.host if request.client else None,
        )

        await self.db.flush()

        token_response = TokenResponse(
            access_token=access_token,
            expires_in=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        )
        login_response = LoginResponse(
            token=token_response,
            user=UserResponse.model_validate(user),
        )
        return login_response, raw_refresh

    # ─── Facebook Auth (Login or Register) ────────────────────────────────────

    async def facebook_auth(
        self, data: FacebookAuthRequest, request: Request
    ) -> tuple[LoginResponse, str]:
        """
        Authenticate or register a user via Facebook OAuth seamlessly.
        """
        email = data.email
        first_name = data.first_name
        last_name = data.last_name
        avatar_url = data.avatar_url

        # 1. If Facebook Access Token was provided, verify with Graph API
        if data.access_token:
            try:
                import httpx
                async with httpx.AsyncClient(timeout=8.0) as client:
                    resp = await client.get(
                        f"https://graph.facebook.com/me?fields=id,name,first_name,last_name,email,picture.type(large)&access_token={data.access_token}"
                    )
                    if resp.status_code == 200:
                        fb_data = resp.json()
                        email = fb_data.get("email") or email
                        first_name = fb_data.get("first_name") or (fb_data.get("name", "User").split()[0])
                        parts = fb_data.get("name", "").split()
                        last_name = fb_data.get("last_name") or (parts[-1] if len(parts) > 1 else "User")
                        picture_data = fb_data.get("picture", {}).get("data", {})
                        avatar_url = picture_data.get("url") or avatar_url
                    else:
                        logger.warning("facebook_graph_failed", status=resp.status_code, body=resp.text)
            except Exception as exc:
                logger.warning("facebook_token_verify_error", error=str(exc))

        if not email:
            if data.facebook_id:
                email = f"fb_{data.facebook_id}@facebook.user"
            elif first_name:
                slug = "".join(c for c in f"{first_name}_{last_name}".lower() if c.isalnum() or c in "._")
                email = f"{slug or 'fb_user'}@facebook.user"
            else:
                email = f"fb_{secrets.token_hex(4)}@facebook.user"

        # 2. Check if user already exists
        user = await self.user_repo.get_by_email(email)

        if user:
            if not user.is_active:
                raise UnauthorizedException("Your account has been suspended. Please contact support.")

            if avatar_url and not user.avatar_url:
                user.avatar_url = avatar_url
            if not user.is_email_verified:
                user.is_email_verified = True

            user.last_login_at = datetime.now(timezone.utc)
            self.db.add(user)
            logger.info("facebook_user_logged_in", user_id=str(user.id), email=email)
        else:
            # 3. Register new user seamlessly with Facebook profile
            role_name = data.role if data.role in ("customer", "owner") else "customer"
            role = await self.role_repo.get_by_name(role_name)

            clean_first_name = (first_name or email.split("@")[0].capitalize() or "Facebook").strip()
            clean_last_name = (last_name or "User").strip()

            user = User(
                email=email,
                password_hash=hash_password(secrets.token_urlsafe(32)),
                first_name=clean_first_name,
                last_name=clean_last_name,
                avatar_url=avatar_url,
                is_email_verified=True,
                identity_verification_status="NOT_STARTED",
                roles=[role] if role else [],
            )
            self.db.add(user)
            await self.db.flush()
            await self.db.refresh(user)
            logger.info("facebook_user_created", user_id=str(user.id), email=email, role=role_name)

        # Platform Maintenance Mode gate: only administrators can log in
        await self._check_maintenance_mode(user)

        # 4. Issue access and refresh tokens
        access_token = create_access_token(
            user_id=user.id,
            role=user.primary_role,
            permissions=user.permission_names,
        )
        raw_refresh = create_refresh_token()
        token_hash = RefreshToken.hash_token(raw_refresh)

        await self.user_repo.create_refresh_token(
            user_id=user.id,
            token_hash=token_hash,
            expires_at=get_refresh_token_expires_at(),
            user_agent=request.headers.get("user-agent", "")[:500],
            ip_address=request.client.host if request.client else None,
        )

        await self.db.flush()

        token_response = TokenResponse(
            access_token=access_token,
            expires_in=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        )
        login_response = LoginResponse(
            token=token_response,
            user=UserResponse.model_validate(user),
        )
        return login_response, raw_refresh

    # ─── Refresh ──────────────────────────────────────────────────────────────


    async def refresh_access_token(self, raw_refresh_token: str) -> TokenResponse:
        """
        Validate the refresh token and issue a new access token.

        Implements token rotation: the old refresh token is revoked and a new one is issued.
        """
        token_hash = RefreshToken.hash_token(raw_refresh_token)
        stored = await self.user_repo.get_refresh_token(token_hash)

        if stored is None:
            raise InvalidTokenException()

        if stored.is_revoked:
            # Possible token reuse attack — revoke all user tokens
            await self.user_repo.revoke_all_user_tokens(stored.user_id)
            logger.warning("refresh_token_reuse_detected", user_id=str(stored.user_id))
            raise InvalidTokenException()

        if stored.expires_at < datetime.now(timezone.utc):
            await self.user_repo.revoke_refresh_token(token_hash)
            raise TokenExpiredException()

        user = await self.user_repo.get_active_by_id(stored.user_id)
        if user is None:
            raise UnauthorizedException()

        # Platform Maintenance Mode gate: only administrators can refresh tokens during maintenance
        await self._check_maintenance_mode(user)

        # Revoke old token (rotation)
        await self.user_repo.revoke_refresh_token(token_hash)

        # Issue new access token
        new_access = create_access_token(
            user_id=user.id,
            role=user.primary_role,
            permissions=user.permission_names,
        )

        return TokenResponse(
            access_token=new_access,
            expires_in=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        )

    # ─── Logout ───────────────────────────────────────────────────────────────

    async def logout(self, raw_refresh_token: str | None, user: User | None) -> None:
        """Revoke the current refresh token (works even if access token expired)."""
        if raw_refresh_token:
            token_hash = RefreshToken.hash_token(raw_refresh_token)
            await self.user_repo.revoke_refresh_token(token_hash)
        logger.info("user_logged_out", user_id=str(user.id) if user else None)

    # ─── Email Verification ───────────────────────────────────────────────────

    async def verify_email(self, token: str) -> UserResponse:
        user = await self.user_repo.get_by_verification_token(token)

        if user is None:
            raise InvalidTokenException()

        if user.is_email_verified:
            return UserResponse.model_validate(user)  # Already verified

        if (
            user.email_verification_expires_at is None
            or user.email_verification_expires_at < datetime.now(timezone.utc)
        ):
            raise TokenExpiredException()

        user.is_email_verified = True
        user.email_verification_token = None
        user.email_verification_expires_at = None
        self.db.add(user)
        await self.db.flush()

        # Send welcome email
        try:
            await self.email_svc.send_welcome_email(
                to_email=user.email,
                first_name=user.first_name,
            )
        except Exception:
            pass

        logger.info("email_verified", user_id=str(user.id))
        return UserResponse.model_validate(user)

    # ─── Forgot Password ──────────────────────────────────────────────────────

    async def forgot_password(self, email: str) -> None:
        """
        Generate a password reset token and send the reset email.

        Always returns success (don't reveal whether email exists).
        """
        user = await self.user_repo.get_by_email(email)
        if user is None:
            # Don't reveal that the user doesn't exist
            logger.info("forgot_password_unknown_email", email=email)
            return

        reset_token = str(uuid.uuid4())
        user.password_reset_token = reset_token
        user.password_reset_expires_at = datetime.now(timezone.utc) + timedelta(hours=1)
        self.db.add(user)
        await self.db.flush()

        try:
            await self.email_svc.send_password_reset_email(
                to_email=user.email,
                first_name=user.first_name,
                token=reset_token,
            )
        except Exception as exc:
            logger.error("reset_email_failed", email=email, error=str(exc))

        logger.info("password_reset_requested", user_id=str(user.id))

    # ─── Reset Password ───────────────────────────────────────────────────────

    async def reset_password(self, token: str, new_password: str) -> None:
        user = await self.user_repo.get_by_reset_token(token)

        if user is None:
            raise InvalidTokenException()

        if (
            user.password_reset_expires_at is None
            or user.password_reset_expires_at < datetime.now(timezone.utc)
        ):
            raise TokenExpiredException()

        is_strong, error_msg = is_password_strong(new_password)
        if not is_strong:
            raise BadRequestException(error_msg)

        user.password_hash = hash_password(new_password)
        user.password_reset_token = None
        user.password_reset_expires_at = None
        self.db.add(user)

        # Revoke all existing refresh tokens for security
        await self.user_repo.revoke_all_user_tokens(user.id)
        await self.db.flush()

        logger.info("password_reset_completed", user_id=str(user.id))

    # ─── Change Password ──────────────────────────────────────────────────────

    async def change_password(
        self,
        user: User,
        current_password: str,
        new_password: str,
    ) -> None:
        if not verify_password(current_password, user.password_hash):
            raise BadRequestException("Current password is incorrect.")

        is_strong, error_msg = is_password_strong(new_password)
        if not is_strong:
            raise BadRequestException(error_msg)

        user.password_hash = hash_password(new_password)
        self.db.add(user)
        await self.user_repo.revoke_all_user_tokens(user.id)
        await self.db.flush()

        logger.info("password_changed", user_id=str(user.id))

    # ─── Resend Verification ──────────────────────────────────────────────────

    async def resend_verification_email(self, user: User) -> None:
        if user.is_email_verified:
            raise BadRequestException("Email is already verified.")

        token = str(uuid.uuid4())
        user.email_verification_token = token
        user.email_verification_expires_at = datetime.now(timezone.utc) + timedelta(hours=24)
        self.db.add(user)
        await self.db.flush()

        await self.email_svc.send_verification_email(
            to_email=user.email,
            first_name=user.first_name,
            token=token,
        )
