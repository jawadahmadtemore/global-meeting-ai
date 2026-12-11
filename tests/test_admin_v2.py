"""Admin panel v2 tests: security, RBAC, CSRF, login flow, 403s.

No network: provider checks are only exercised for the database /
not-configured paths. DB tests use a temp SQLite file and dependency
overrides for get_session / get_admin_settings.
"""
import asyncio
import os
import re
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.admin import routes
from app.admin.rbac import PERMISSIONS, ROLES, has_permission, permissions_for
from app.admin.security import (
    create_session_token, get_session_secret, hash_password,
    parse_session_token, validate_csrf, verify_password,
)
from app.core.config import Settings
from app.models.entities import Admin, Base, Meeting, SubscriptionPlan, User


# --- pure logic ---------------------------------------------------------------
def test_password_hash_verify():
    stored = hash_password("correct horse battery")
    assert stored.startswith("pbkdf2$")
    assert verify_password("correct horse battery", stored)
    assert not verify_password("wrong", stored)
    assert not verify_password("correct horse battery", "garbage")
    assert hash_password("x") != hash_password("x")  # random salt


def test_session_sign_tamper_expiry():
    secret = b"test-secret"
    token = create_session_token("root", "super_admin", secret, hours=1)
    payload = parse_session_token(token, secret)
    assert payload["u"] == "root" and payload["r"] == "super_admin" and payload["csrf"]
    body, sig = token.split(".")
    assert parse_session_token(body + "." + sig[::-1], secret) is None  # tampered sig
    assert parse_session_token(token, b"other-secret") is None
    expired = create_session_token("root", "super_admin", secret, hours=1,
                                   now=time.time() - 7200)
    assert parse_session_token(expired, secret) is None
    assert parse_session_token("", secret) is None
    assert parse_session_token(token, b"") is None


def test_session_secret_derivation_no_default():
    assert get_session_secret(Settings(session_secret="abc")) != b""
    # No secret material at all -> empty, never an invented default.
    assert get_session_secret(Settings(
        session_secret="", admin_initial_password="", admin_password_hash="",
        telegram_bot_token="")) == b""


def test_csrf_validate():
    payload = {"csrf": "token-123"}
    assert validate_csrf(payload, "token-123")
    assert not validate_csrf(payload, "token-124")
    assert not validate_csrf(payload, "")
    assert not validate_csrf({}, "token-123")
    assert validate_csrf("raw-token", "raw-token")


def test_rbac_matrix():
    # analyst: read-only
    assert has_permission("analyst", "view")
    assert has_permission("analyst", "users.view")
    assert has_permission("analyst", "meetings.view")
    for denied in ("meetings.export", "users.manage", "users.delete",
                   "meetings.cancel", "settings.edit", "backup.create",
                   "backup.restore", "admins.manage", "services.test"):
        assert not has_permission("analyst", denied), denied
    # support: + export
    assert has_permission("support", "meetings.export")
    assert not has_permission("support", "users.manage")
    assert not has_permission("support", "meetings.cancel")
    # moderator: + user block, meeting cancel/retry
    assert has_permission("moderator", "users.manage")
    assert has_permission("moderator", "meetings.cancel")
    assert has_permission("moderator", "meetings.retry")
    assert not has_permission("moderator", "users.delete")
    assert not has_permission("moderator", "settings.edit")
    # administrator: + settings/backup view+create/users delete/roles
    for allowed in ("settings.view", "settings.edit", "backup.view",
                    "backup.create", "users.delete", "users.role", "users.plan"):
        assert has_permission("administrator", allowed), allowed
    assert not has_permission("administrator", "backup.restore")
    assert not has_permission("administrator", "admins.manage")
    # super_admin: everything; unknown role: nothing
    assert permissions_for("super_admin") == frozenset(PERMISSIONS)
    assert permissions_for("nobody") == frozenset()
    assert set(ROLES) == {"super_admin", "administrator", "moderator",
                          "support", "analyst"}


# --- app / DB fixtures ----------------------------------------------------------
def _make_app(tmp_path, settings):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path}/admin-test.db")
    maker = async_sessionmaker(engine, expire_on_commit=False)

    async def init():
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        async with maker() as session:
            session.add(Admin(username="root", password_hash=hash_password("root-password-1"),
                              role="super_admin", is_active=True))
            session.add(Admin(username="looker", password_hash=hash_password("looker-password-1"),
                              role="analyst", is_active=True))
            session.add(SubscriptionPlan(name="free", meetings_per_month=10,
                                         minutes_per_month=300, price_usd=0.0))
            user = User(telegram_id=111, username="demo", first_name="Demo")
            session.add(user)
            await session.flush()
            session.add(Meeting(user_id=user.id, platform="zoom", title="Demo meeting",
                                status="done", duration_minutes=12.5))
            await session.commit()

    asyncio.run(init())
    app = FastAPI()
    app.include_router(routes.router)

    async def override_session():
        async with maker() as session:
            yield session

    app.dependency_overrides[routes.get_session] = override_session
    app.dependency_overrides[routes.get_admin_settings] = lambda: settings
    return app


@pytest.fixture()
def client(tmp_path):
    settings = Settings(session_secret="test-session-secret",
                        admin_username="root", admin_initial_password="",
                        telegram_bot_token="")
    return TestClient(_make_app(tmp_path, settings), follow_redirects=False)


def _csrf_from(html):
    match = re.search(r'name="csrf_token" value="([^"]+)"', html)
    assert match, "csrf token not found in page"
    return match.group(1)


def _login(client, username, password):
    page = client.get("/admin/login")
    assert page.status_code == 200
    resp = client.post("/admin/login", data={
        "username": username, "password": password,
        "csrf_token": _csrf_from(page.text)})
    return resp


def test_login_flow_and_dashboard(client):
    # Unauthenticated -> redirect to login
    resp = client.get("/admin")
    assert resp.status_code == 303 and "/admin/login" in resp.headers["location"]
    # Bad password -> back to login with error, no session cookie
    resp = _login(client, "root", "wrong-password")
    assert resp.status_code == 303 and "error=" in resp.headers["location"]
    assert "gma_admin=" not in resp.headers.get("set-cookie", "")
    # Good login -> dashboard with stats, httponly cookie
    resp = _login(client, "root", "root-password-1")
    assert resp.status_code == 303 and resp.headers["location"].startswith("/admin?")
    assert "httponly" in resp.headers.get("set-cookie", "").lower()
    dash = client.get("/admin")
    assert dash.status_code == 200 and "Overview" in dash.text
    assert "Demo meeting" in dash.text
    users = client.get("/admin/users")
    assert users.status_code == 200 and "Demo" in users.text
    meetings = client.get("/admin/meetings")
    assert meetings.status_code == 200 and "Demo meeting" in meetings.text
    for path in ("/admin/live", "/admin/services", "/admin/settings",
                 "/admin/audit", "/admin/backup", "/admin/admins"):
        assert client.get(path).status_code == 200, path
    # Export works for super_admin
    export = client.get("/admin/meetings/1/export/txt")
    assert export.status_code == 200 and b"Demo meeting" in export.content
    # Logout (CSRF from dashboard) ends the session
    csrf = _csrf_from(dash.text)
    out = client.post("/admin/logout", data={"csrf_token": csrf})
    assert out.status_code == 303
    assert client.get("/admin").status_code == 303


def test_analyst_read_only_403_on_post(client):
    resp = _login(client, "looker", "looker-password-1")
    assert resp.status_code == 303
    assert client.get("/admin").status_code == 200
    assert client.get("/admin/users").status_code == 200
    # No settings/backup/admins pages for analyst
    assert client.get("/admin/settings").status_code == 403
    assert client.get("/admin/backup").status_code == 403
    assert client.get("/admin/admins").status_code == 403
    # Export denied
    assert client.get("/admin/meetings/1/export/txt").status_code == 403
    csrf = _csrf_from(client.get("/admin").text)
    # POST actions denied even with a valid CSRF token
    resp = client.post("/admin/settings", data={
        "csrf_token": csrf, "default_language": "en",
        "summary_interval_minutes": "5", "max_meeting_minutes": "60",
        "retention_days": "30", "backup_retention_days": "30"})
    assert resp.status_code == 403
    resp = client.post("/admin/users/1/action",
                       data={"csrf_token": csrf, "action": "block"})
    assert resp.status_code == 403
    resp = client.post("/admin/backup/create", data={"csrf_token": csrf})
    assert resp.status_code == 403


def test_csrf_required_on_post(client):
    _login(client, "root", "root-password-1")
    resp = client.post("/admin/settings", data={
        "csrf_token": "forged", "default_language": "en",
        "summary_interval_minutes": "5", "max_meeting_minutes": "60",
        "retention_days": "30", "backup_retention_days": "30"})
    assert resp.status_code == 403
    resp = client.post("/admin/users/1/action", data={"action": "block"})
    assert resp.status_code == 403


def test_login_csrf_required(client):
    client.get("/admin/login")
    resp = client.post("/admin/login", data={
        "username": "root", "password": "root-password-1", "csrf_token": "forged"})
    assert resp.status_code == 403


def test_bootstrap_from_env_and_setup_page(tmp_path):
    # No admins + env credentials -> first login creates super_admin.
    settings = Settings(session_secret="s3cret", admin_username="boss",
                        admin_initial_password="boss-password-123",
                        telegram_bot_token="")
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path}/boot.db")
    maker = async_sessionmaker(engine, expire_on_commit=False)

    async def init():
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
    asyncio.run(init())
    app = FastAPI()
    app.include_router(routes.router)

    async def override_session():
        async with maker() as session:
            yield session
    app.dependency_overrides[routes.get_session] = override_session
    app.dependency_overrides[routes.get_admin_settings] = lambda: settings
    boot_client = TestClient(app, follow_redirects=False)
    resp = _login(boot_client, "boss", "boss-password-123")
    assert resp.status_code == 303
    assert boot_client.get("/admin/admins").status_code == 200

    # No admins + no env credentials -> setup instructions, no default login.
    settings2 = Settings(session_secret="", admin_username="admin",
                         admin_initial_password="", admin_password_hash="",
                         telegram_bot_token="")
    engine2 = create_async_engine(f"sqlite+aiosqlite:///{tmp_path}/empty.db")
    maker2 = async_sessionmaker(engine2, expire_on_commit=False)

    async def init2():
        async with engine2.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
    asyncio.run(init2())
    app2 = FastAPI()
    app2.include_router(routes.router)

    async def override_session2():
        async with maker2() as session:
            yield session
    app2.dependency_overrides[routes.get_session] = override_session2
    app2.dependency_overrides[routes.get_admin_settings] = lambda: settings2
    fresh = TestClient(app2, follow_redirects=False)
    page = fresh.get("/admin/login")
    assert page.status_code == 200 and "Setup required" in page.text
    assert "ADMIN_INITIAL_PASSWORD" in page.text


def test_settings_save_backup_and_admin_create(client):
    _login(client, "root", "root-password-1")
    csrf = _csrf_from(client.get("/admin/settings").text)
    resp = client.post("/admin/settings", data={
        "csrf_token": csrf, "default_language": "en",
        "summary_interval_minutes": "10", "max_meeting_minutes": "120",
        "retention_days": "45", "backup_retention_days": "15",
        "notifications_enabled": "true"})
    assert resp.status_code == 303
    page = client.get("/admin/settings")
    assert 'value="10"' in page.text and 'value="45"' in page.text
    # Backup create downloads JSON and is recorded
    csrf = _csrf_from(client.get("/admin/backup").text)
    resp = client.post("/admin/backup/create", data={"csrf_token": csrf})
    assert resp.status_code == 200
    assert resp.json()["format"] == "global-meeting-ai-backup-v2"
    assert "global-meeting-ai-backup-" in client.get("/admin/backup").text
    # Restore without typed confirmation does nothing
    csrf = _csrf_from(client.get("/admin/backup").text)
    resp = client.post("/admin/backup/restore",
                       data={"csrf_token": csrf, "confirm": "yes"},
                       files={"file": ("b.json", b"{}", "application/json")})
    assert resp.status_code == 303 and "RESTORE" in resp.headers["location"]
    # Create a moderator admin, who can then log in
    csrf = _csrf_from(client.get("/admin/admins").text)
    resp = client.post("/admin/admins/create", data={
        "csrf_token": csrf, "username": "mod1",
        "password": "mod-password-123", "role": "moderator"})
    assert resp.status_code == 303
    assert "mod1" in client.get("/admin/admins").text


def test_login_lockout_after_five_failures(client):
    for _ in range(5):
        _login(client, "looker", "wrong-password")
    resp = _login(client, "looker", "looker-password-1")
    assert resp.status_code == 303 and "error=" in resp.headers["location"]
    assert client.get("/admin").status_code == 303  # still not logged in
