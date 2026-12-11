"""Transcription via configured provider: Gemini (free) or OpenAI Whisper."""
from app.services.transcription.openai_transcribe import transcribe_audio, TranscriptionError


async def transcribe_with_provider(settings, filename: str, data: bytes, language: str = "") -> dict:
    provider = settings.resolved_ai_provider
    if provider == "gemini":
        from app.services.ai.gemini import gemini_transcribe, GeminiError
        try:
            return await gemini_transcribe(settings.gemini_key, settings.gemini_model, filename, data, language)
        except GeminiError as e:
            raise TranscriptionError(str(e)) from e
    if provider == "openai":
        return await transcribe_audio(settings.openai_api_key, settings.openai_transcribe_model,
                                      filename, data, language)
    raise TranscriptionError(
        "AI transcription is not configured. Set GOOGLE_API_KEY (free Gemini, "
        "aistudio.google.com) or OPENAI_API_KEY in Render env vars.")
