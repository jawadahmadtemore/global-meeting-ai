import json, re, logging
from app.core.languages import language_name
log = logging.getLogger(__name__)
class AIError(Exception): pass

def parse_analysis_json(raw: str) -> dict:
    """Robustly parse model JSON; fall back to summary-only."""
    empty = {"summary": "", "decisions": [], "tasks": [], "questions": [], "key_points": []}
    if not raw: return empty
    text = raw.strip()
    m = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if m: text = m.group(1).strip()
    start, end = text.find("{"), text.rfind("}")
    if start >= 0 and end > start:
        try:
            data = json.loads(text[start:end+1])
            out = dict(empty); out["summary"] = str(data.get("summary", ""))
            for k in ("decisions", "questions", "key_points"):
                v = data.get(k, []); out[k] = [str(x) for x in v] if isinstance(v, list) else [str(v)]
            tasks = []
            for t in data.get("tasks", []) if isinstance(data.get("tasks", []), list) else []:
                if isinstance(t, dict): tasks.append({"task": str(t.get("task", "")), "owner": str(t.get("owner", "")), "deadline": str(t.get("deadline", ""))})
                elif str(t).strip(): tasks.append({"task": str(t), "owner": "", "deadline": ""})
            out["tasks"] = [t for t in tasks if t["task"]]
            return out
        except Exception:
            pass
    empty["summary"] = raw.strip()[:8000]; return empty

def format_timestamp(seconds: float) -> str:
    s = int(max(0, seconds or 0)); h, rem = divmod(s, 3600); m, sec = divmod(rem, 60)
    return f"{h:02d}:{m:02d}:{sec:02d}" if h else f"{m:02d}:{sec:02d}"

def format_transcript(segments) -> str:
    lines = []
    for seg in segments:
        if isinstance(seg, dict):
            lines.append(f"[{format_timestamp(seg.get('start', seg.get('start_seconds', 0)))}] {seg.get('speaker','Speaker')}: {seg.get('text','')}")
        else:
            lines.append(f"[{format_timestamp(seg.start_seconds)}] {seg.speaker}: {seg.text}")
    return "\n".join(lines)

async def _chat(api_key, model, system, user):
    if not api_key: raise AIError("OPENAI_API_KEY is not configured. AI summary is unavailable.")
    try:
        from openai import AsyncOpenAI
    except ImportError as e: raise AIError("openai package is not installed.") from e
    client = AsyncOpenAI(api_key=api_key)
    try:
        resp = await client.chat.completions.create(model=model, temperature=0.2,
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}])
    except Exception as e: raise AIError(f"OpenAI request failed: {e}") from e
    return resp.choices[0].message.content or ""

async def analyze_transcript(api_key, model, transcript: str, language="en", kind="final") -> dict:
    if not transcript.strip():
        return {"summary": "No speech was transcribed.", "decisions": [], "tasks": [], "questions": [], "key_points": []}
    lang = language_name(language)
    system = (f"You are a professional meeting analyst. Reply ONLY with valid JSON in {lang}: "
      '{"summary":"...","decisions":["..."],"tasks":[{"task":"...","owner":"...","deadline":"..."}],'
      '"questions":["..."],"key_points":["..."]}. Extract only what was actually said; do not invent owners/deadlines.')
    raw = await _chat(api_key, model, system, f"Meeting transcript ({kind}):\n\n{transcript[:60000]}")
    return parse_analysis_json(raw)

async def translate_text(api_key, model, text: str, target_language: str) -> str:
    return await _chat(api_key, model, f"Translate accurately into {language_name(target_language)}. Keep structure. Reply only with the translation.", text[:60000])
