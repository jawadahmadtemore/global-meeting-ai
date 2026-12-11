"""Web Admin Panel routes (prefix /admin).

Auth: signed HMAC session cookie + CSRF token on every POST.
RBAC: every route/action checks a named permission server-side
(app.admin.rbac); denial renders a 403 page. All actions are audited.
Tests may override the ``get_session`` / ``get_admin_settings``
dependencies.
"""
import json
import math
import os
from datetime import datetime, timezone
from urllib.parse import urlencode

from fastapi import APIRouter, BackgroundTasks, Depends, File, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates
from sqlalchemy import delete, select

from app.admin import service
from app.admin.rbac import ROLES, has_permission, is_valid_role, permissions_for
from app.admin.security import (
    COOKIE_NAME, CSRF_COOKIE_NAME, create_session_token, get_session_secret,
    hash_password, new_csrf_token, parse_session_token, validate_csrf,
)
from app.core.config import get_settings
from app.db.session import session_maker
from app.models.entities import Admin, BackupMetadata, Meeting, Notification, User

router = APIRouter(prefix="/admin", tags=["admin"])
templates = Jinja2Templates(directory=os.path.join(os.path.dirname(__file__), "templates"))
templates.env.autoescape = True

MEETING_STATUSES = ("created", "joining", "in_call", "recording", "processing",
                    "done", "failed", "cancelled", "left")
PLATFORMS = ("zoom", "google_meet", "teams", "audio_upload")
USER_ROLES = ("user", "moderator", "administrator")


# --- dependencies (overridable in tests) -----------------------------------
async def get_session():
    async with session_maker()() as session:
        yield session


def get_admin_settings():
    return get_settings()


# --- helpers -----------------------------------------------------------------
def _client_ip(request):
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[0].strip()[:64]
    return request.client.host if request.client else ""


def _render(request, name, ctx=None, status_code=200):
    context = {"request": request, "admin": None, "perms": frozenset(),
               "csrf_token": "", "active": "", "msg": request.query_params.get("msg", ""),
               "error": ""}
    context.update(ctx or {})
    return templates.TemplateResponse(request, name, context, status_code=status_code)


def _error(request, code, heading, detail, admin=None, csrf_token=""):
    perms = permissions_for(admin["role"]) if admin else frozenset()
    return _render(request, "error.html",
                   {"code": code, "heading": heading, "detail": detail,
                    "admin": admin, "perms": perms, "csrf_token": csrf_token},
                   status_code=code)


def _redirect(path, msg=""):
    if msg:
        path = f"{path}?{urlencode({'msg': msg})}"
    return RedirectResponse(path, status_code=303)


async def _current_admin(request, session, settings):
    """Validate cookie + that the admin still exists and is active.
    Returns (admin_dict, session_payload) or (None, None)."""
    secret = get_session_secret(settings)
    payload = parse_session_token(request.cookies.get(COOKIE_NAME, ""), secret)
    if not payload:
        return None, None
    row = await service.get_admin_by_username(session, payload.get("u", ""))
    if row is None or not row.is_active:
        return None, None
    return {"id": row.id, "username": row.username, "role": row.role}, payload


async def _guard(request, session, settings, permission):
    """Return (admin, payload, error_response). Exactly one of admin /
    error_response is set."""
    admin, payload = await _current_admin(request, session, settings)
    if admin is None:
        return None, None, _redirect("/admin/login")
    if not has_permission(admin["role"], permission):
        return None, None, _error(
            request, 403, "Forbidden",
            f"Your role ({admin['role']}) does not have the '{permission}' permission.",
            admin=admin, csrf_token=payload["csrf"])
    return admin, payload, None


def _ctx(admin, payload, active, extra=None):
    ctx = {"admin": admin, "perms": permissions_for(admin["role"]),
           "csrf_token": payload["csrf"], "active": active}
    ctx.update(extra or {})
    return ctx


async def _form(request):
    form = await request.form()
    return {k: v for k, v in form.items() if isinstance(v, str)}


def _csrf_ok(payload, form):
    return validate_csrf(payload, form.get("csrf_token", ""))


def _csrf_error(request, admin, payload):
    return _error(request, 403, "Forbidden", "Invalid or missing CSRF token.",
                  admin=admin, csrf_token=payload["csrf"])


def _page_params(request):
    try:
        page = max(1, int(request.query_params.get("page", "1")))
    except ValueError:
        page = 1
    return page


def _pages(total, per_page):
    return max(1, math.ceil(total / per_page))


# --- auth ----------------------------------------------------------------------
@router.get("/login", response_class=HTMLResponse)
async def login_page(request: Request, session=Depends(get_session),
                     settings=Depends(get_admin_settings)):
    admin, _ = await _current_admin(request, session, settings)
    if admin is not None:
        return _redirect("/admin")
    await service.ensure_bootstrap_admin(session, settings)
    await session.commit()
    setup_needed = (await service.admin_count(session)) == 0
    csrf = new_csrf_token()
    response = _render(request, "login.html",
                       {"csrf_token": csrf, "setup_needed": setup_needed,
                        "error": request.query_params.get("error", "")})
    response.set_cookie(CSRF_COOKIE_NAME, csrf, httponly=True, samesite="lax",
                        secure=_is_https(request), max_age=3600)
    return response


def _is_https(request):
    return (request.url.scheme == "https"
            or request.headers.get("x-forwarded-proto", "").lower() == "https")


@router.post("/login")
async def login_submit(request: Request, session=Depends(get_session),
                       settings=Depends(get_admin_settings)):
    form = await _form(request)
    if not validate_csrf(request.cookies.get(CSRF_COOKIE_NAME, ""), form.get("csrf_token", "")):
        return _error(request, 403, "Forbidden", "Invalid or missing CSRF token. Reload the login page.")
    secret = get_session_secret(settings)
    if not secret:
        return _error(request, 503, "Setup required",
                      "Set SESSION_SECRET (or ADMIN_INITIAL_PASSWORD) in the server "
                      "environment, then restart. No default secret is used.")
    admin, error = await service.authenticate_admin(
        session, settings, form.get("username", ""), form.get("password", ""),
        ip=_client_ip(request))
    await session.commit()
    if admin is None:
        return _redirect(f"/admin/login?{urlencode({'error': error})}")
    hours = int(getattr(settings, "admin_session_hours", 12) or 12)
    token = create_session_token(admin.username, admin.role, secret, hours=hours)
    response = _redirect("/admin", "Welcome back.")
    response.set_cookie(COOKIE_NAME, token, httponly=True, samesite="lax",
                        secure=_is_https(request), max_age=max(1, hours) * 3600)
    response.delete_cookie(CSRF_COOKIE_NAME)
    return response


@router.post("/logout")
async def logout(request: Request, session=Depends(get_session),
                 settings=Depends(get_admin_settings)):
    admin, payload = await _current_admin(request, session, settings)
    form = await _form(request)
    if admin is not None:
        if not _csrf_ok(payload, form):
            return _csrf_error(request, admin, payload)
        await service.audit_admin(session, admin["username"], "admin.logout", "", _client_ip(request))
        await session.commit()
    response = _redirect("/admin/login", "Logged out.")
    response.delete_cookie(COOKIE_NAME)
    return response


# --- dashboard -------------------------------------------------------------------
@router.get("", response_class=HTMLResponse)
@router.get("/", response_class=HTMLResponse)
async def dashboard(request: Request, session=Depends(get_session),
                    settings=Depends(get_admin_settings)):
    admin, payload, err = await _guard(request, session, settings, "view")
    if err:
        return err
    stats = await service.overview_stats(session)
    return _render(request, "dashboard.html", _ctx(admin, payload, "dashboard", {"stats": stats}))


# --- users -------------------------------------------------------------------------
@router.get("/users", response_class=HTMLResponse)
async def users_page(request: Request, session=Depends(get_session),
                     settings=Depends(get_admin_settings)):
    admin, payload, err = await _guard(request, session, settings, "users.view")
    if err:
        return err
    q = request.query_params.get("q", "")
    status = request.query_params.get("status", "")
    plan_raw = request.query_params.get("plan_id", "")
    plan_id = int(plan_raw) if plan_raw.isdigit() else None
    page = _page_params(request)
    rows, total = await service.list_users(session, q=q, status=status,
                                           plan_id=plan_id, page=page)
    plans = await service.list_plans(session)
    qs = urlencode({"q": q, "status": status, "plan_id": plan_raw})
    return _render(request, "users.html", _ctx(admin, payload, "users", {
        "users": rows, "total": total, "q": q, "status": status, "plan_id": plan_id,
        "plans": plans, "plan_names": {p.id: p.name for p in plans},
        "page": page, "pages": _pages(total, 20), "qs": qs}))


@router.get("/users/{user_id}", response_class=HTMLResponse)
async def user_detail_page(request: Request, user_id: int, session=Depends(get_session),
                           settings=Depends(get_admin_settings)):
    admin, payload, err = await _guard(request, session, settings, "users.view")
    if err:
        return err
    detail = await service.get_user_detail(session, user_id)
    if detail is None:
        return _error(request, 404, "Not found", "User not found.",
                      admin=admin, csrf_token=payload["csrf"])
    plans = await service.list_plans(session)
    return _render(request, "user_detail.html", _ctx(admin, payload, "users", {
        "detail": detail, "plans": plans, "user_roles": USER_ROLES}))


_USER_ACTION_PERMS = {
    "activate": "users.manage", "deactivate": "users.manage",
    "block": "users.manage", "unblock": "users.manage",
    "set_role": "users.role", "set_plan": "users.plan",
    "delete_data": "users.delete",
}


@router.post("/users/{user_id}/action")
async def user_action(request: Request, user_id: int, session=Depends(get_session),
                      settings=Depends(get_admin_settings)):
    form = await _form(request)
    action = form.get("action", "")
    permission = _USER_ACTION_PERMS.get(action)
    if permission is None:
        admin, payload, err = await _guard(request, session, settings, "users.view")
        if err:
            return err
        return _error(request, 400, "Bad request", "Unknown action.",
                      admin=admin, csrf_token=payload["csrf"])
    admin, payload, err = await _guard(request, session, settings, permission)
    if err:
        return err
    if not _csrf_ok(payload, form):
        return _csrf_error(request, admin, payload)
    user = (await session.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if user is None:
        return _error(request, 404, "Not found", "User not found.",
                      admin=admin, csrf_token=payload["csrf"])
    ip = _client_ip(request)
    if action in ("activate", "unblock"):
        user.status = "active"
    elif action == "deactivate":
        user.status = "deactivated"
    elif action == "block":
        user.status = "blocked"
    elif action == "set_role":
        role = form.get("role", "user")
        if role not in USER_ROLES:  # super_admin is never a bot-user role
            return _error(request, 400, "Bad request", "Invalid role.",
                          admin=admin, csrf_token=payload["csrf"])
        user.role = role
    elif action == "set_plan":
        plan_raw = form.get("plan_id", "")
        user.plan_id = int(plan_raw) if plan_raw.isdigit() else None
    elif action == "delete_data":
        if form.get("confirm", "") != "DELETE":
            return _redirect(f"/admin/users/{user_id}",
                             "Type DELETE to confirm data deletion. Nothing was deleted.")
        await session.execute(delete(Notification).where(Notification.user_id == user.id))
        await service.audit_admin(session, admin["username"], "admin.user_delete_data",
                                  f"user_id={user.id} telegram_id={user.telegram_id}", ip)
        await session.delete(user)  # meetings/segments cascade
        await session.commit()
        return _redirect("/admin/users", "User data deleted.")
    await service.audit_admin(session, admin["username"], f"admin.user_{action}",
                              f"user_id={user.id} telegram_id={user.telegram_id}", ip)
    await session.commit()
    return _redirect(f"/admin/users/{user_id}", "Done.")


# --- meetings ------------------------------------------------------------------------
@router.get("/meetings", response_class=HTMLResponse)
async def meetings_page(request: Request, session=Depends(get_session),
                        settings=Depends(get_admin_settings)):
    admin, payload, err = await _guard(request, session, settings, "meetings.view")
    if err:
        return err
    q = request.query_params.get("q", "")
    status = request.query_params.get("status", "")
    platform = request.query_params.get("platform", "")
    page = _page_params(request)
    rows, total = await service.list_meetings(session, q=q, status=status,
                                              platform=platform, page=page)
    qs = urlencode({"q": q, "status": status, "platform": platform})
    return _render(request, "meetings.html", _ctx(admin, payload, "meetings", {
        "meetings": rows, "total": total, "q": q, "status": status, "platform": platform,
        "statuses": MEETING_STATUSES, "platforms": PLATFORMS,
        "page": page, "pages": _pages(total, 20), "qs": qs}))


@router.get("/meetings/{meeting_id}", response_class=HTMLResponse)
async def meeting_detail_page(request: Request, meeting_id: int,
                              session=Depends(get_session),
                              settings=Depends(get_admin_settings)):
    admin, payload, err = await _guard(request, session, settings, "meetings.view")
    if err:
        return err
    detail = await service.get_meeting_detail(session, meeting_id)
    if detail is None:
        return _error(request, 404, "Not found", "Meeting not found.",
                      admin=admin, csrf_token=payload["csrf"])
    return _render(request, "meeting_detail.html",
                   _ctx(admin, payload, "meetings", {"detail": detail}))


@router.get("/meetings/{meeting_id}/export/{fmt}")
async def meeting_export(request: Request, meeting_id: int, fmt: str,
                         session=Depends(get_session),
                         settings=Depends(get_admin_settings)):
    admin, payload, err = await _guard(request, session, settings, "meetings.export")
    if err:
        return err
    if fmt not in ("txt", "pdf", "docx"):
        return _error(request, 400, "Bad request", "Format must be txt, pdf or docx.",
                      admin=admin, csrf_token=payload["csrf"])
    detail = await service.get_meeting_detail(session, meeting_id)
    if detail is None:
        return _error(request, 404, "Not found", "Meeting not found.",
                      admin=admin, csrf_token=payload["csrf"])
    meeting, summary = detail["meeting"], detail["final_summary"]
    try:
        from app.reports import export as report_export
        data = {"txt": report_export.export_txt, "pdf": report_export.export_pdf,
                "docx": report_export.export_docx}[fmt](meeting, summary)
    except Exception:
        if fmt != "txt":
            return _error(request, 500, "Export failed",
                          f"{fmt.upper()} export is unavailable in this deployment; "
                          "TXT export still works.", admin=admin, csrf_token=payload["csrf"])
        lines = [f"Meeting #{meeting.id}: {meeting.title}", f"Status: {meeting.status}", ""]
        if summary:
            lines += ["SUMMARY", summary.content or "", ""]
        lines.append("TRANSCRIPT")
        lines += [f"{s.speaker}: {s.text}" for s in meeting.segments]
        data = "\n".join(lines).encode("utf-8")
    await service.audit_admin(session, admin["username"], "admin.meeting_export",
                              f"meeting_id={meeting_id} format={fmt}", _client_ip(request))
    await session.commit()
    media = {"txt": "text/plain; charset=utf-8", "pdf": "application/pdf",
             "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"}[fmt]
    return Response(data, media_type=media, headers={
        "Content-Disposition": f'attachment; filename="meeting-{meeting_id}.{fmt}"'})


@router.post("/meetings/{meeting_id}/cancel")
async def meeting_cancel(request: Request, meeting_id: int, session=Depends(get_session),
                         settings=Depends(get_admin_settings)):
    admin, payload, err = await _guard(request, session, settings, "meetings.cancel")
    if err:
        return err
    form = await _form(request)
    if not _csrf_ok(payload, form):
        return _csrf_error(request, admin, payload)
    meeting = (await session.execute(
        select(Meeting).where(Meeting.id == meeting_id))).scalar_one_or_none()
    if meeting is None:
        return _error(request, 404, "Not found", "Meeting not found.",
                      admin=admin, csrf_token=payload["csrf"])
    note = "Meeting marked cancelled."
    if meeting.provider_bot_id:
        try:
            from app.services.meeting.recall import RecallProvider
            provider = RecallProvider(getattr(settings, "recall_api_key", ""),
                                      getattr(settings, "recall_api_base_url", ""))
            leave = getattr(provider, "leave_bot", None) or getattr(provider, "leave", None)
            if leave is None:
                note = ("Meeting marked cancelled in the database, but the provider "
                        "adapter has no leave method — the bot may still be in the call.")
            else:
                await leave(meeting.provider_bot_id)
                note = "Meeting cancelled and provider bot told to leave."
        except Exception as exc:
            note = (f"Meeting marked cancelled in the database, but telling the "
                    f"provider bot to leave failed: {exc}"[:400])
    meeting.status = "cancelled"
    meeting.ended_at = datetime.now(timezone.utc)
    await service.audit_admin(session, admin["username"], "admin.meeting_cancel",
                              f"meeting_id={meeting_id}", _client_ip(request))
    await session.commit()
    return _redirect(f"/admin/meetings/{meeting_id}", note)


@router.post("/meetings/{meeting_id}/retry")
async def meeting_retry(request: Request, meeting_id: int,
                        background: BackgroundTasks, session=Depends(get_session),
                        settings=Depends(get_admin_settings)):
    admin, payload, err = await _guard(request, session, settings, "meetings.retry")
    if err:
        return err
    form = await _form(request)
    if not _csrf_ok(payload, form):
        return _csrf_error(request, admin, payload)
    meeting = (await session.execute(
        select(Meeting).where(Meeting.id == meeting_id))).scalar_one_or_none()
    if meeting is None:
        return _error(request, 404, "Not found", "Meeting not found.",
                      admin=admin, csrf_token=payload["csrf"])
    if meeting.status not in ("failed", "cancelled"):
        return _redirect(f"/admin/meetings/{meeting_id}",
                         f"Only failed/cancelled meetings can be retried (now: {meeting.status}).")
    meeting.status = "processing"
    meeting.error_message = ""
    await service.audit_admin(session, admin["username"], "admin.meeting_retry",
                              f"meeting_id={meeting_id}", _client_ip(request))
    await session.commit()
    try:
        from app.services.orchestrator import finalize_meeting
        background.add_task(finalize_meeting, meeting_id)
        note = "Retry started in the background."
    except Exception as exc:
        note = f"Meeting reset to processing, but finalize could not start: {exc}"[:400]
    return _redirect(f"/admin/meetings/{meeting_id}", note)


# --- live / services -------------------------------------------------------------------
@router.get("/live", response_class=HTMLResponse)
async def live_page(request: Request, session=Depends(get_session),
                    settings=Depends(get_admin_settings)):
    admin, payload, err = await _guard(request, session, settings, "live.view")
    if err:
        return err
    data = await service.live_data(session)
    return _render(request, "live.html", _ctx(admin, payload, "live", {"data": data}))


@router.get("/services", response_class=HTMLResponse)
async def services_page(request: Request, session=Depends(get_session),
                        settings=Depends(get_admin_settings)):
    admin, payload, err = await _guard(request, session, settings, "services.view")
    if err:
        return err
    return _render(request, "services.html", _ctx(admin, payload, "services", {
        "config": service.masked_config(settings),
        "usage": await service.usage_by_provider(session), "result": None}))


@router.post("/services/test", response_class=HTMLResponse)
async def services_test(request: Request, session=Depends(get_session),
                        settings=Depends(get_admin_settings)):
    admin, payload, err = await _guard(request, session, settings, "services.test")
    if err:
        return err
    form = await _form(request)
    if not _csrf_ok(payload, form):
        return _csrf_error(request, admin, payload)
    result = await service.check_service(session, settings, form.get("service", ""))
    await service.audit_admin(session, admin["username"], "admin.service_test",
                              f"{result['service']}: ok={result['ok']} {result['detail']}",
                              _client_ip(request))
    await session.commit()
    return _render(request, "services.html", _ctx(admin, payload, "services", {
        "config": service.masked_config(settings),
        "usage": await service.usage_by_provider(session), "result": result}))


# --- settings ----------------------------------------------------------------------------
_SETTING_FIELDS = ("default_language", "auto_translate", "summary_interval_minutes",
                   "max_meeting_minutes", "maintenance_mode", "notifications_enabled",
                   "retention_days", "backup_retention_days")
_BOOL_SETTINGS = ("auto_translate", "maintenance_mode", "notifications_enabled")
_INT_RANGES = {"summary_interval_minutes": (1, 120), "max_meeting_minutes": (1, 1440),
               "retention_days": (1, 3650), "backup_retention_days": (1, 3650)}


async def _settings_values(session):
    from app.services.settings_service import DEFAULT_SETTINGS, get_setting
    values = {}
    for key in _SETTING_FIELDS:
        values[key] = str(await get_setting(session, key, DEFAULT_SETTINGS.get(key, "")))
    return values


@router.get("/settings", response_class=HTMLResponse)
async def settings_page(request: Request, session=Depends(get_session),
                        settings=Depends(get_admin_settings)):
    admin, payload, err = await _guard(request, session, settings, "settings.view")
    if err:
        return err
    return _render(request, "settings.html", _ctx(admin, payload, "settings", {
        "values": await _settings_values(session), "plans": await service.list_plans(session)}))


@router.post("/settings")
async def settings_save(request: Request, session=Depends(get_session),
                        settings=Depends(get_admin_settings)):
    admin, payload, err = await _guard(request, session, settings, "settings.edit")
    if err:
        return err
    form = await _form(request)
    if not _csrf_ok(payload, form):
        return _csrf_error(request, admin, payload)
    from app.services.settings_service import set_setting
    changed = []
    for key in _SETTING_FIELDS:
        if key in _BOOL_SETTINGS:
            value = "true" if form.get(key) == "true" else "false"
        elif key == "default_language":
            value = form.get(key, "ps")
            if value not in ("ps", "fa", "en"):
                return _error(request, 400, "Bad request", "Invalid language.",
                              admin=admin, csrf_token=payload["csrf"])
        else:
            raw = form.get(key, "")
            if not raw.isdigit():
                return _error(request, 400, "Bad request", f"{key} must be a number.",
                              admin=admin, csrf_token=payload["csrf"])
            low, high = _INT_RANGES[key]
            value = str(max(low, min(high, int(raw))))
        await set_setting(session, key, value)
        changed.append(f"{key}={value}")
    await service.audit_admin(session, admin["username"], "admin.settings_update",
                              ", ".join(changed), _client_ip(request))
    await session.commit()
    return _redirect("/admin/settings", "Settings saved.")


# --- audit ---------------------------------------------------------------------------------
@router.get("/audit", response_class=HTMLResponse)
async def audit_page(request: Request, session=Depends(get_session),
                     settings=Depends(get_admin_settings)):
    admin, payload, err = await _guard(request, session, settings, "audit.view")
    if err:
        return err
    action = request.query_params.get("action", "")
    actor = request.query_params.get("actor", "")
    page = _page_params(request)
    rows, total = await service.list_audit(session, action=action, actor=actor, page=page)
    qs = urlencode({"action": action, "actor": actor})
    return _render(request, "audit.html", _ctx(admin, payload, "audit", {
        "rows": rows, "total": total, "action": action, "actor": actor,
        "page": page, "pages": _pages(total, 30), "qs": qs}))


# --- backup ----------------------------------------------------------------------------------
@router.get("/backup", response_class=HTMLResponse)
async def backup_page(request: Request, session=Depends(get_session),
                      settings=Depends(get_admin_settings)):
    admin, payload, err = await _guard(request, session, settings, "backup.view")
    if err:
        return err
    return _render(request, "backup.html", _ctx(admin, payload, "backup", {
        "backups": await service.list_backups(session)}))


@router.post("/backup/create")
async def backup_create(request: Request, session=Depends(get_session),
                        settings=Depends(get_admin_settings)):
    admin, payload, err = await _guard(request, session, settings, "backup.create")
    if err:
        return err
    form = await _form(request)
    if not _csrf_ok(payload, form):
        return _csrf_error(request, admin, payload)
    from app.services.backup import export_backup
    try:
        from app.services.backup import backup_to_bytes
    except ImportError:
        def backup_to_bytes(data):
            return json.dumps(data, ensure_ascii=False, indent=1).encode("utf-8")
    data = backup_to_bytes(await export_backup(session))
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    filename = f"global-meeting-ai-backup-{stamp}.json"
    session.add(BackupMetadata(filename=filename, size_bytes=len(data),
                               kind="json_export", created_by=admin["username"]))
    await service.audit_admin(session, admin["username"], "admin.backup_create",
                              f"{filename} ({len(data)} bytes)", _client_ip(request))
    await session.commit()
    return Response(data, media_type="application/json", headers={
        "Content-Disposition": f'attachment; filename="{filename}"'})


@router.post("/backup/restore")
async def backup_restore(request: Request, file: UploadFile = File(...),
                         session=Depends(get_session),
                         settings=Depends(get_admin_settings)):
    admin, payload, err = await _guard(request, session, settings, "backup.restore")
    if err:
        return err
    form = await _form(request)
    if not _csrf_ok(payload, form):
        return _csrf_error(request, admin, payload)
    if form.get("confirm", "") != "RESTORE":
        return _redirect("/admin/backup",
                         "Type RESTORE to confirm. Nothing was restored.")
    raw = await file.read()
    try:
        data = json.loads(raw.decode("utf-8"))
    except Exception:
        return _error(request, 400, "Bad request", "Uploaded file is not valid JSON.",
                      admin=admin, csrf_token=payload["csrf"])
    from app.services.backup import import_backup
    try:
        counts = await import_backup(session, data)
    except Exception as exc:
        await session.rollback()
        return _error(request, 400, "Restore failed", str(exc)[:500],
                      admin=admin, csrf_token=payload["csrf"])
    session.add(BackupMetadata(filename=file.filename or "restore.json",
                               size_bytes=len(raw), kind="json_restore",
                               created_by=admin["username"]))
    await service.audit_admin(session, admin["username"], "admin.backup_restore",
                              f"tables={ {k: v for k, v in counts.items() if v} }",
                              _client_ip(request))
    await session.commit()
    return _redirect("/admin/backup", "Backup restored.")


# --- admin management (super_admin) ------------------------------------------------------------
@router.get("/admins", response_class=HTMLResponse)
async def admins_page(request: Request, session=Depends(get_session),
                      settings=Depends(get_admin_settings)):
    admin, payload, err = await _guard(request, session, settings, "admins.manage")
    if err:
        return err
    return _render(request, "admins.html", _ctx(admin, payload, "admins", {
        "admins": await service.list_admins(session), "roles": ROLES}))


@router.post("/admins/create")
async def admins_create(request: Request, session=Depends(get_session),
                        settings=Depends(get_admin_settings)):
    admin, payload, err = await _guard(request, session, settings, "admins.manage")
    if err:
        return err
    form = await _form(request)
    if not _csrf_ok(payload, form):
        return _csrf_error(request, admin, payload)
    username = form.get("username", "").strip()
    password = form.get("password", "")
    role = form.get("role", "analyst")
    if not username or len(password) < 10 or not is_valid_role(role):
        return _redirect("/admin/admins",
                         "Username required, password min 10 characters, valid role required.")
    if await service.get_admin_by_username(session, username) is not None:
        return _redirect("/admin/admins", "That username already exists.")
    session.add(Admin(username=username, password_hash=hash_password(password),
                      role=role, is_active=True))
    await service.audit_admin(session, admin["username"], "admin.admin_create",
                              f"username={username} role={role}", _client_ip(request))
    await session.commit()
    return _redirect("/admin/admins", "Admin created.")


async def _admin_target(request, session, settings, admin_id, form):
    """Guard + CSRF + target lookup for admin-management POSTs."""
    admin, payload, err = await _guard(request, session, settings, "admins.manage")
    if err:
        return None, None, None, err
    if not _csrf_ok(payload, form):
        return None, None, None, _csrf_error(request, admin, payload)
    target = (await session.execute(
        select(Admin).where(Admin.id == admin_id))).scalar_one_or_none()
    if target is None:
        return None, None, None, _error(request, 404, "Not found", "Admin not found.",
                                        admin=admin, csrf_token=payload["csrf"])
    return admin, payload, target, None


@router.post("/admins/{admin_id}/deactivate")
async def admins_deactivate(request: Request, admin_id: int, session=Depends(get_session),
                            settings=Depends(get_admin_settings)):
    form = await _form(request)
    admin, payload, target, err = await _admin_target(request, session, settings, admin_id, form)
    if err:
        return err
    if target.username == admin["username"]:
        return _redirect("/admin/admins", "You cannot deactivate your own account.")
    target.is_active = False
    await service.audit_admin(session, admin["username"], "admin.admin_deactivate",
                              f"username={target.username}", _client_ip(request))
    await session.commit()
    return _redirect("/admin/admins", "Admin deactivated.")


@router.post("/admins/{admin_id}/activate")
async def admins_activate(request: Request, admin_id: int, session=Depends(get_session),
                          settings=Depends(get_admin_settings)):
    form = await _form(request)
    admin, payload, target, err = await _admin_target(request, session, settings, admin_id, form)
    if err:
        return err
    target.is_active = True
    target.failed_logins = 0
    target.locked_until = None
    await service.audit_admin(session, admin["username"], "admin.admin_activate",
                              f"username={target.username}", _client_ip(request))
    await session.commit()
    return _redirect("/admin/admins", "Admin activated.")


@router.post("/admins/{admin_id}/reset-password")
async def admins_reset_password(request: Request, admin_id: int, session=Depends(get_session),
                                settings=Depends(get_admin_settings)):
    form = await _form(request)
    admin, payload, target, err = await _admin_target(request, session, settings, admin_id, form)
    if err:
        return err
    new_password = form.get("new_password", "")
    if len(new_password) < 10:
        return _redirect("/admin/admins", "New password must be at least 10 characters.")
    target.password_hash = hash_password(new_password)
    target.failed_logins = 0
    target.locked_until = None
    await service.audit_admin(session, admin["username"], "admin.admin_reset_password",
                              f"username={target.username}", _client_ip(request))
    await session.commit()
    return _redirect("/admin/admins", "Password reset.")
