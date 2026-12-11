import re
from urllib.parse import urlparse

PATTERNS = [
 ("zoom", re.compile(r"(^|\.)zoom\.us$", re.I), re.compile(r"^/(j|w|my|s)/", re.I)),
 ("google_meet", re.compile(r"^meet\.google\.com$", re.I), re.compile(r"^/[a-z]{3}-[a-z]{4}-[a-z]{3}", re.I)),
 ("microsoft_teams", re.compile(r"(^|\.)teams\.(microsoft|live)\.com$", re.I), re.compile(r"^/(l/meetup-join|meet)/", re.I)),
]

def validate_meeting_url(url: str):
    """Return (platform, normalized_url) or (None, error_message)."""
    if not url or len(url) > 2048:
        return None, "URL is empty or too long."
    url = url.strip()
    if not url.startswith(("https://", "http://")):
        return None, "URL must start with https://"
    p = urlparse(url)
    if p.scheme != "https":
        return None, "Only https:// meeting links are accepted."
    host = (p.hostname or "").lower()
    if not host or "." not in host:
        return None, "Invalid host in URL."
    for platform, host_re, path_re in PATTERNS:
        if host_re.search(host):
            if path_re.search(p.path or "/"):
                return platform, url
            return None, f"This looks like a {platform} link but the meeting path is missing. Paste the full join link."
    return None, "Unsupported link. Send a Zoom (zoom.us/j/...), Google Meet (meet.google.com/xxx-xxxx-xxx), or Microsoft Teams (teams.microsoft.com/l/meetup-join/...) link."

def platform_label(platform: str) -> str:
    return {"zoom": "Zoom", "google_meet": "Google Meet", "microsoft_teams": "Microsoft Teams", "upload": "Audio upload"}.get(platform, platform)
