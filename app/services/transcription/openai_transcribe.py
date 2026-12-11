import logging
log = logging.getLogger(__name__)
class TranscriptionError(Exception): pass

async def transcribe_audio(api_key: str, model: str, filename: str, data: bytes, language: str = "") -> dict:
    """Transcribe with OpenAI. Returns {text, language, segments:[{speaker,text,start,end}]}.
    Language auto-detected when language is empty/auto. Supports ps/fa/en/ar/ur etc.
    Note: whisper-1 verbose_json gives timestamps but not true diarization;
    segments are labelled 'Speaker' unless provider returns speaker fields.
    """
    if not api_key:
        raise TranscriptionError("OPENAI_API_KEY is not configured. Transcription is unavailable.")
    try:
        from openai import AsyncOpenAI
    except ImportError as e:
        raise TranscriptionError("openai package is not installed.") from e
    client = AsyncOpenAI(api_key=api_key)
    kwargs = {"model": model, "file": (filename, data), "response_format": "verbose_json"}
    if language and language != "auto":
        kwargs["language"] = language
    try:
        resp = await client.audio.transcriptions.create(**kwargs)
    except Exception as e:
        raise TranscriptionError(f"OpenAI transcription failed: {e}") from e
    segments = []
    for seg in getattr(resp, "segments", None) or []:
        get = (lambda k, d=None: seg.get(k, d)) if isinstance(seg, dict) else (lambda k, d=None: getattr(seg, k, d))
        text = str(get("text", "") or "").strip()
        if text:
            segments.append({"speaker": str(get("speaker", "Speaker") or "Speaker"), "text": text,
                             "start": float(get("start", 0) or 0), "end": float(get("end", 0) or 0)})
    text = str(getattr(resp, "text", "") or "").strip()
    if not segments and text:
        segments = [{"speaker": "Speaker", "text": text, "start": 0.0, "end": 0.0}]
    return {"text": text, "language": str(getattr(resp, "language", "") or ""), "segments": segments}
