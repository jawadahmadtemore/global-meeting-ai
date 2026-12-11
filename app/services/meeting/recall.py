"""Recall.ai adapter — real HTTP integration.
Recall.ai provides a meeting-bot API for Zoom / Google Meet / Microsoft Teams
(and others). Official Zoom/Meet/Teams APIs alone do not offer a generic
third-party bot that joins arbitrary meeting links, which is why a provider
like Recall.ai is required. Docs: https://docs.recall.ai
Never fakes a join: missing key or HTTP error raises MeetingProviderError.
"""
import asyncio, logging
import httpx
from app.services.meeting.base import MeetingProvider, ProviderBot, MeetingProviderError, MeetingNotConfigured

log = logging.getLogger(__name__)

def map_recall_status(raw: dict) -> str:
    code = ""
    changes = raw.get("status_changes") or []
    if changes and isinstance(changes[-1], dict):
        code = str(changes[-1].get("code", ""))
    code = code or str(raw.get("status", {}).get("code", "") if isinstance(raw.get("status"), dict) else raw.get("status", ""))
    mapping = {
        "joining_call": "joining", "in_waiting_room": "joining", "in_call_not_recording": "in_call",
        "in_call_recording": "recording", "recording_permission_allowed": "in_call",
        "recording_permission_denied": "failed", "call_ended": "processing", "done": "done",
        "fatal": "failed", "analysis_done": "done",
    }
    return mapping.get(code, code or "joining")

def parse_transcript_payload(data) -> list[dict]:
    """Normalize Recall transcript (list of utterances) to segments."""
    segments = []
    items = data if isinstance(data, list) else data.get("transcript", []) if isinstance(data, dict) else []
    for item in items or []:
        if not isinstance(item, dict): continue
        speaker = item.get("speaker") or (item.get("participant") or {}).get("name") or "Speaker"
        words = item.get("words") or []
        if words:
            text = " ".join(str(w.get("text", "")) for w in words).strip()
            start = words[0].get("start_timestamp", {}).get("relative", 0) if isinstance(words[0].get("start_timestamp"), dict) else words[0].get("start", 0)
            end = words[-1].get("end_timestamp", {}).get("relative", start) if isinstance(words[-1].get("end_timestamp"), dict) else words[-1].get("end", start)
        else:
            text = str(item.get("text", "")).strip(); start = item.get("start", 0); end = item.get("end", start)
        if text:
            segments.append({"speaker": str(speaker), "text": text, "start": float(start or 0), "end": float(end or 0)})
    return segments

def parse_webhook(payload: dict) -> dict:
    """Return {event, bot_id, status, segments} from a Recall webhook payload."""
    event = str(payload.get("event", ""))
    data = payload.get("data") or {}
    bot = data.get("bot") or {}
    bot_id = str(bot.get("id") or data.get("bot_id") or payload.get("bot_id") or "")
    segments = []
    if "transcript" in event:
        # Real-time transcript events carry words + participant.
        inner = data.get("data") or data
        words = inner.get("words") or []
        participant = inner.get("participant") or {}
        text = " ".join(str(w.get("text", "")) for w in words).strip() or str(inner.get("text", "")).strip()
        if text:
            start = 0.0
            if words and isinstance(words[0].get("start_timestamp"), dict):
                start = float(words[0]["start_timestamp"].get("relative", 0) or 0)
            segments.append({"speaker": str(participant.get("name") or "Speaker"), "text": text, "start": start, "end": start})
    status = ""
    if "status" in event or event.startswith("bot."):
        status = map_recall_status(data if isinstance(data, dict) else {})
        code = str((data.get("status") or {}).get("code", "")) if isinstance(data.get("status"), dict) else ""
        if code: status = map_recall_status({"status": {"code": code}})
    return {"event": event, "bot_id": bot_id, "status": status, "segments": segments}

class RecallProvider(MeetingProvider):
    name = "recall"
    def __init__(self, api_key: str, base_url: str):
        self.api_key = api_key; self.base_url = base_url.rstrip("/")

    def _headers(self):
        if not self.api_key:
            raise MeetingNotConfigured("RECALL_API_KEY is not configured. Live meeting joining is unavailable until a Recall.ai account/key is added.")
        return {"Authorization": f"Token {self.api_key}", "Content-Type": "application/json", "Accept": "application/json"}

    async def _request(self, method, path, json_body=None):
        headers = self._headers(); last = None
        for attempt in range(3):
            try:
                async with httpx.AsyncClient(timeout=30) as client:
                    r = await client.request(method, f"{self.base_url}{path}", headers=headers, json=json_body)
                if r.status_code in (429, 500, 502, 503) and attempt < 2:
                    await asyncio.sleep(2 ** attempt); continue
                if r.status_code >= 400:
                    raise MeetingProviderError(f"Recall.ai API error {r.status_code}: {r.text[:500]}")
                return r.json() if r.content else {}
            except httpx.HTTPError as e:
                last = e
                if attempt < 2: await asyncio.sleep(2 ** attempt); continue
                raise MeetingProviderError(f"Recall.ai network error: {e}") from e
        raise MeetingProviderError(f"Recall.ai request failed: {last}")

    async def create_bot(self, meeting_url, bot_name, webhook_url=""):
        body = {
            "meeting_url": meeting_url,
            "bot_name": bot_name,
            "recording_config": {
                "transcript": {"provider": {"recallai_streaming": {}}},
                "realtime_endpoints": ([{"type": "webhook", "url": webhook_url, "events": ["transcript.data", "participant_events.join"]}] if webhook_url else []),
            },
        }
        data = await self._request("POST", "/bot/", body)
        if not data.get("id"):
            raise MeetingProviderError(f"Recall.ai did not return a bot id: {str(data)[:300]}")
        return ProviderBot(id=str(data["id"]), status=map_recall_status(data), raw=data)

    async def get_bot(self, bot_id):
        data = await self._request("GET", f"/bot/{bot_id}/")
        return ProviderBot(id=str(data.get("id", bot_id)), status=map_recall_status(data), raw=data)

    async def leave_bot(self, bot_id):
        await self._request("POST", f"/bot/{bot_id}/leave_call/")

    async def get_transcript(self, bot_id):
        bot = await self.get_bot(bot_id)
        recordings = bot.raw.get("recordings") or []
        for rec in recordings:
            media = ((rec.get("media_shortcuts") or {}).get("transcript") or {})
            url = (media.get("data") or {}).get("download_url") or media.get("download_url")
            if url:
                async with httpx.AsyncClient(timeout=60) as client:
                    r = await client.get(url)
                    if r.status_code < 400:
                        return parse_transcript_payload(r.json())
        # Older API shape
        try:
            data = await self._request("GET", f"/bot/{bot_id}/transcript/")
            return parse_transcript_payload(data)
        except MeetingProviderError:
            return []
