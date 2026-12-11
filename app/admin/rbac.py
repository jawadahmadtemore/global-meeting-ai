"""Role-based access control for the web admin panel.

Roles (least -> most privileged): analyst, support, moderator,
administrator, super_admin. Every admin route/action checks a named
permission server-side via :func:`has_permission`.
"""

ROLES = ("analyst", "support", "moderator", "administrator", "super_admin")

# Permission names used by routes/templates.
PERMISSIONS = (
    "view",              # dashboard overview
    "users.view",
    "users.manage",      # activate / deactivate / block / unblock
    "users.delete",      # delete a user's data
    "users.role",        # change a bot user's role (never super_admin)
    "users.plan",        # assign subscription plan
    "meetings.view",
    "meetings.export",   # txt/pdf/docx download
    "meetings.cancel",   # cancel live agent
    "meetings.retry",    # retry failed meeting processing
    "live.view",
    "services.view",
    "services.test",     # run provider connectivity tests
    "settings.view",
    "settings.edit",
    "audit.view",
    "backup.view",
    "backup.create",
    "backup.restore",    # super_admin only
    "admins.manage",     # super_admin only
)

_ANALYST = frozenset({"view", "users.view", "meetings.view", "live.view", "audit.view"})
_SUPPORT = _ANALYST | {"meetings.export", "services.view"}
_MODERATOR = _SUPPORT | {"users.manage", "meetings.cancel", "meetings.retry"}
_ADMINISTRATOR = _MODERATOR | {
    "users.delete", "users.role", "users.plan",
    "services.test", "settings.view", "settings.edit",
    "backup.view", "backup.create",
}
_SUPER_ADMIN = frozenset(PERMISSIONS)

PERMISSION_MATRIX = {
    "analyst": _ANALYST,
    "support": _SUPPORT,
    "moderator": _MODERATOR,
    "administrator": _ADMINISTRATOR,
    "super_admin": _SUPER_ADMIN,
}


def has_permission(role: str, permission: str) -> bool:
    """True if `role` may perform `permission`. Unknown roles: no access."""
    return permission in PERMISSION_MATRIX.get((role or "").strip().lower(), frozenset())


def permissions_for(role: str) -> frozenset:
    return PERMISSION_MATRIX.get((role or "").strip().lower(), frozenset())


def is_valid_role(role: str) -> bool:
    return (role or "").strip().lower() in PERMISSION_MATRIX


def assignable_admin_roles(actor_role: str) -> tuple:
    """Admin roles `actor_role` may grant. Only super_admin manages admins,
    and nobody below super_admin may create/grant super_admin."""
    if actor_role == "super_admin":
        return ROLES
    if actor_role == "administrator":
        return tuple(r for r in ROLES if r != "super_admin")
    return ()
