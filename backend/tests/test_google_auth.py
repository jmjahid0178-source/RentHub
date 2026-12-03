"""
Tests — Google OAuth Authentication & Account Creation

Covers:
1. Public Google OAuth config endpoint (`/api/v1/auth/google/config`).
2. Rejecting spoofed email-only payloads without a verified Google token.
3. Rejecting invalid / unverified / audience-mismatched Google tokens.
4. Creating a new account (`customer` or `owner`) with a verified Google `access_token`.
5. Signing in an existing user with a verified Google `credential` (`id_token`).
"""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import selectinload

from app.auth.password import hash_password
from app.core.config import settings
from app.database.base import Base
from app.database.redis import get_redis
from app.database.session import get_db
from app.main import create_application
from app.models.user import Role, User


class _FakeHttpResponse:
    def __init__(self, status_code: int, payload: dict[str, Any]):
        self.status_code = status_code
        self._payload = payload

    def json(self) -> dict[str, Any]:
        return self._payload


@pytest_asyncio.fixture(scope="function")
async def google_auth_env(monkeypatch):
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    table_names = [
        "users",
        "roles",
        "permissions",
        "user_roles",
        "role_permissions",
        "refresh_tokens",
        "identity_verifications",
        "lister_applications",
        "system_settings",
    ]
    tables = [Base.metadata.tables[n] for n in table_names if n in Base.metadata.tables]
    async with engine.begin() as conn:
        await conn.run_sync(lambda c: Base.metadata.create_all(c, tables=tables))

    factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as db:
        db.add_all(
            [
                Role(name="customer", description="Customer"),
                Role(name="owner", description="Owner"),
            ]
        )
        await db.commit()

        app = create_application()

        async def override_get_db():
            try:
                yield db
                await db.commit()
            except Exception:
                await db.rollback()
                raise

        mock_redis = AsyncMock()
        mock_redis.ping.return_value = True

        async def override_get_redis():
            return mock_redis

        app.dependency_overrides[get_db] = override_get_db
        app.dependency_overrides[get_redis] = override_get_redis

        monkeypatch.setattr(
            settings,
            "GOOGLE_CLIENT_ID",
            "881405096289-testclient.apps.googleusercontent.com",
        )

        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            yield client, db

    await engine.dispose()


@pytest.mark.asyncio
class TestGoogleAuth:
    async def test_google_config_endpoint_exposes_client_id(self, google_auth_env):
        client, _ = google_auth_env
        resp = await client.get("/api/v1/auth/google/config")
        assert resp.status_code == 200
        body = resp.json()
        assert body["success"] is True
        assert body["data"]["enabled"] is True
        assert (
            body["data"]["client_id"]
            == "881405096289-testclient.apps.googleusercontent.com"
        )

    async def test_rejects_raw_email_without_google_token(self, google_auth_env):
        client, _ = google_auth_env
        resp = await client.post(
            "/api/v1/auth/google",
            json={
                "email": "attacker@gmail.com",
                "first_name": "Attacker",
                "role": "customer",
            },
        )
        assert resp.status_code == 401

    async def test_rejects_unverified_google_email_and_aud_mismatch(
        self, google_auth_env, monkeypatch
    ):
        client, _ = google_auth_env

        class FakeAsyncClient:
            def __init__(self, *args, **kwargs):
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, *args):
                return False

            async def get(self, url: str, params=None, headers=None):
                if "tokeninfo" in url and params and params.get("id_token") == "bad-aud":
                    return _FakeHttpResponse(
                        200,
                        {
                            "aud": "other-client.apps.googleusercontent.com",
                            "email": "victim@gmail.com",
                            "email_verified": "true",
                        },
                    )
                if "tokeninfo" in url and params and params.get("id_token") == "unverified":
                    return _FakeHttpResponse(
                        200,
                        {
                            "aud": settings.GOOGLE_CLIENT_ID,
                            "email": "unverified@gmail.com",
                            "email_verified": "false",
                        },
                    )
                return _FakeHttpResponse(400, {"error": "invalid_token"})

        monkeypatch.setattr("httpx.AsyncClient", FakeAsyncClient)

        r_aud = await client.post(
            "/api/v1/auth/google",
            json={"credential": "bad-aud", "role": "customer"},
        )
        assert r_aud.status_code == 401

        r_unverified = await client.post(
            "/api/v1/auth/google",
            json={"credential": "unverified", "role": "customer"},
        )
        assert r_unverified.status_code == 401

        r_invalid = await client.post(
            "/api/v1/auth/google",
            json={"credential": "expired-token", "role": "customer"},
        )
        assert r_invalid.status_code == 401

    async def test_creates_new_owner_account_from_verified_access_token(
        self, google_auth_env, monkeypatch
    ):
        client, db = google_auth_env

        class FakeAsyncClient:
            def __init__(self, *args, **kwargs):
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, *args):
                return False

            async def get(self, url: str, params=None, headers=None):
                if "tokeninfo" in url:
                    assert params == {"access_token": "valid-google-access-token"}
                    return _FakeHttpResponse(
                        200,
                        {
                            "aud": settings.GOOGLE_CLIENT_ID,
                            "email": "newowner@gmail.com",
                            "email_verified": "true",
                        },
                    )
                if "userinfo" in url:
                    assert headers == {"Authorization": "Bearer valid-google-access-token"}
                    return _FakeHttpResponse(
                        200,
                        {
                            "sub": "google-sub-123",
                            "email": "NewOwner@Gmail.com",
                            "email_verified": True,
                            "given_name": "Nadia",
                            "family_name": "Rahman",
                            "picture": "https://lh3.googleusercontent.com/a/avatar",
                        },
                    )
                return _FakeHttpResponse(404, {})

        monkeypatch.setattr("httpx.AsyncClient", FakeAsyncClient)

        resp = await client.post(
            "/api/v1/auth/google",
            json={
                "access_token": "valid-google-access-token",
                "email": "spoofed-ignored@gmail.com",
                "role": "owner",
            },
        )
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert data["token"]["access_token"]
        assert data["user"]["email"] == "newowner@gmail.com"
        assert data["user"]["first_name"] == "Nadia"
        assert data["user"]["last_name"] == "Rahman"
        assert data["user"]["is_email_verified"] is True
        assert data["user"]["is_owner"] is True
        assert "refresh_token" in resp.cookies

        saved = (
            await db.execute(
                select(User)
                .where(User.email == "newowner@gmail.com")
                .options(selectinload(User.roles))
            )
        ).scalar_one()
        assert saved.avatar_url == "https://lh3.googleusercontent.com/a/avatar"
        assert [r.name for r in saved.roles] == ["owner"]

    async def test_signs_in_existing_user_with_verified_id_token(
        self, google_auth_env, monkeypatch
    ):
        client, db = google_auth_env
        customer_role = (
            await db.execute(select(Role).where(Role.name == "customer"))
        ).scalar_one()
        existing = User(
            email="existing.renter@gmail.com",
            password_hash=hash_password("ExistingPass123!"),
            first_name="Rafiq",
            last_name="Ahmed",
            is_email_verified=False,
            roles=[customer_role],
        )
        db.add(existing)
        await db.commit()

        class FakeAsyncClient:
            def __init__(self, *args, **kwargs):
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, *args):
                return False

            async def get(self, url: str, params=None, headers=None):
                assert "tokeninfo" in url
                assert params == {"id_token": "valid-id-token"}
                return _FakeHttpResponse(
                    200,
                    {
                        "aud": settings.GOOGLE_CLIENT_ID,
                        "email": "existing.renter@gmail.com",
                        "email_verified": "true",
                        "given_name": "Rafiq",
                        "family_name": "Ahmed",
                        "picture": "https://lh3.googleusercontent.com/a/rafiq",
                    },
                )

        monkeypatch.setattr("httpx.AsyncClient", FakeAsyncClient)

        resp = await client.post(
            "/api/v1/auth/google",
            json={"credential": "valid-id-token", "role": "customer"},
        )
        assert resp.status_code == 200
        body = resp.json()["data"]
        assert body["user"]["email"] == "existing.renter@gmail.com"
        assert body["user"]["is_email_verified"] is True
        assert body["user"]["avatar_url"] == "https://lh3.googleusercontent.com/a/rafiq"
