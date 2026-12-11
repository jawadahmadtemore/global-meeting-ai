LANGUAGES = {
 "en": "English", "ps": "Pashto (پښتو)", "fa": "Dari / Persian (دری)",
 "ar": "Arabic (العربية)", "ur": "Urdu (اردو)", "hi": "Hindi",
 "tr": "Turkish", "ru": "Russian", "de": "German", "fr": "French",
 "es": "Spanish", "zh": "Chinese",
}
# Whisper supports ps/fa/en/ar/ur and many more; auto-detect when language=None.
def language_name(code: str) -> str:
    return LANGUAGES.get((code or "en").lower(), code or "English")
