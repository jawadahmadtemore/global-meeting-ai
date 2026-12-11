"""Google Gemini provider via REST (generativelanguage.googleapis.com).

Free-tier friendly: get a key at https://aistudio.google.com/apikey and set
GOOGLE_API_KEY. Audio is sent inline as base64; Gemini's inline limit is
about 20 MB total request size, so larger files raise a clear error.
"""
import base64
import json
import logging
import mimetypes
import re

log = logging.getLogger(__name__)

GEMINI_BASE = "https://generativelanguage.googleapis.com/v1beta"
MAX_INLINE_AUDIO_BYTES = 18 * 1024 * 1024  # stay under ~20MB request limit


class GeminiError(Exception):
    pass


def build_generate_payload(system: str, user: str, audio: tuple[str, bytes] | None = None) -> dict:
    parts = [{"text": user}]
    if audio:
        mime, data = audio
        parts.append({"inline_data": {"mime_type": mime, "data": base64.b64encode(data).decode()}})
    payload = {
        "contents": [{"role": "user", "parts": parts}],
        "generationConfig": {"temperature": 0.2},
    }
    if system:
        payload["system_instruction"] = {"parts": [{"text": system}]}
    return payload


def parse_gemini_response(payload: dict) -> str:
    """Extract text from a generateContent response. Raises GeminiError."""
    if not isinstance(payload, dict):
        raise GeminiError("Unexpected Gemini response.")
    if payload.get("error"):
        err = payload["error"]
        raise GeminiError(f"Gemini API error: {err.get('message', err) if isinstance(err, dict) else err}")
    candidates = payload.get("candidates") or []
    if not candidates:
        feedback = payload.get("promptFeedback") or {}
        raise GeminiError(f"Gemini returned no answer. {feedback.get('blockReason', '')}".strip())
    parts = ((candidates[0].get("content") or {}).get("parts")) or []
    text = "".join(p.get("text", "") for p in parts if isinstance(p, dict)).strip()
    if not text:
        raise GeminiError("Gemini returned an empty answer.")
    return text


def parse_transcript_json(raw: str) -> dict:
    """Parse Gemini transcription JSON -> {text, language, segments}."""
    text = (raw or "").strip()
    m = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if m:
        text = m.group(1).strip()
    start, end = text.find("{"), text.rfind("}")
    if start >= 0 and end > start:
        try:
            data = json.loads(text[start:end + 1])
            segments = []
            for seg in data.get("segments", []) if isinstance(data.get("segments", []), list) else []:
                if not isinstance(seg, dict):
                    continue
                seg_text = str(seg.get("text", "")).strip()
                if not seg_text:
                    continue
                segments.append({
                    "speaker": str(seg.get("speaker") or "Speaker"),
                    "text": seg_text,
                    "start": _to_seconds(seg.get("start", seg.get("start_seconds", 0))),
                    "end": _to_seconds(seg.get("end", seg.get("end_seconds", 0))),
                })
            full = str(data.get("text", "")).strip() or " ".join(s["text"] for s in segments)
            if not segments and full:
                segments = [{"speaker": "Speaker", "text": full, "start": 0.0, "end": 0.0}]
            return {"text": full, "language": str(data.get("language", "") or ""), "segments": segments}
        except Exception:
            pass
    # Fallback: treat whole reply as plain transcript.
    plain = text.strip()
    return {"text": plain, "language": "",
            "segments": [{"speaker": "Speaker", "text": plain, "start": 0.0, "end": 0.0}] if plain else []}


def _to_seconds(value) -> float:
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        value = value.strip()
        if re.fullmatch(r"\d+(\.\d+)?", value):
            return float(value)
        parts = value.split(":")
        try:
            nums = [float(p) for p in parts]
        except ValueError:
            return 0.0
        total = 0.0
        for n in nums:
            total = total * 60 + n
        return total
    return 0.0


def guess_audio_mime(filename: str) -> str:
    mime, _ = mimetypes.guess_type(filename or "")
    if mime and mime.startswith("audio/"):
        return mime
    ext = (filename or "").lower().rsplit(".", 1)[-1]
    return {"ogg": "audio/ogg", "oga": "audio/ogg", "opus": "audio/ogg",
            "mp3": "audio/mpeg", "m4a": "audio/mp4", "wav": "audio/wav",
            "flac": "audio/flac", "aac": "audio/aac", "webm": "audio/webm"}.get(ext, "audio/ogg")


async def _generate(api_key: str, model: str, payload: dict) -> str:
    if not api_key:
        raise GeminiError("GOOGLE_API_KEY is not configured. Get a free key at aistudio.google.com.")
    import httpx
    url = f"{GEMINI_BASE}/models/{model}:generateContent"
    try:
        async with httpx.AsyncClient(timeout=180) as client:
            resp = await client.post(url, json=payload, headers={"x-goog-api-key": api_key})
    except Exception as e:
        raise GeminiError(f"Gemini request failed: {e}") from e
    if resp.status_code != 200:
        raise GeminiError(f"Gemini API error {resp.status_code}: {resp.text[:300]}")
    return parse_gemini_response(resp.json())


async def gemini_chat(api_key: str, model: str, system: str, user: str) -> str:
    return await _generate(api_key, model, build_generate_payload(system, user))


async def gemini_transcribe(api_key: str, model: str, filename: str, data: bytes, language: str = "") -> dict:
    if len(data) > MAX_INLINE_AUDIO_BYTES:
        raise GeminiError(
            f"Audio file is too large for Gemini inline transcription "
            f"({len(data) // (1024 * 1024)} MB, limit ~18 MB). "
            f"Send a shorter/compressed file, or configure OPENAI_API_KEY.")
    lang_hint = f" The spoken language is likely '{language}'." if language and language != "auto" else \
        " Detect the spoken language automatically (may be Pashto, Dari, English, Arabic, Urdu, or another language)."
    prompt = (
        "Transcribe this audio exactly as spoken." + lang_hint +
        " Split into segments by speaker change or natural pauses. "
        "Reply ONLY with valid JSON: "
        '{"language":"<ISO code>","text":"<full transcript>",'
        '"segments":[{"speaker":"Speaker 1","text":"...","start":0,"end":5}]} '
        "where start/end are seconds from the beginning. Do not translate; keep the original language.")
    raw = await _generate(api_key, model,
                          build_generate_payload("", prompt, audio=(guess_audio_mime(filename), data)))
    return parse_transcript_json(raw)
