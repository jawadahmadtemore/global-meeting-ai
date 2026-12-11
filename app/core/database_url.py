"""DATABASE_URL normalization for Render, Neon, and local SQLite.

- Render gives ``postgres://...`` or ``postgresql://...``.
- Neon gives ``postgresql://user:pass@host/db?sslmode=require&channel_binding=require``.
  asyncpg does not accept ``sslmode``/``channel_binding`` query params, so we
  strip them and report that SSL must be enabled via connect_args instead.
- SQLite URLs pass through unchanged.
"""
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

_STRIP_PARAMS = {"sslmode", "channel_binding", "sslcert", "sslkey", "sslrootcert"}


def normalize_database_url(url: str) -> tuple[str, bool]:
    """Return (async-sqlalchemy-url, ssl_required)."""
    if not url:
        return url, False
    url = url.strip()
    if url.startswith("sqlite"):
        return url, False
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    if url.startswith("postgresql+asyncpg://"):
        base = url
    elif url.startswith("postgresql://"):
        base = "postgresql+asyncpg://" + url[len("postgresql://"):]
    else:
        return url, False

    parsed = urlparse(base)
    params = parse_qsl(parsed.query, keep_blank_values=True)
    ssl_required = False
    kept = []
    for key, value in params:
        lk = key.lower()
        if lk in _STRIP_PARAMS:
            if lk == "sslmode" and value.lower() in ("require", "verify-ca", "verify-full", "prefer"):
                ssl_required = True
            continue
        kept.append((key, value))
    # Neon hosts always require SSL even if the param was trimmed by the user.
    if parsed.hostname and parsed.hostname.endswith(".neon.tech"):
        ssl_required = True
    cleaned = urlunparse(parsed._replace(query=urlencode(kept)))
    return cleaned, ssl_required
