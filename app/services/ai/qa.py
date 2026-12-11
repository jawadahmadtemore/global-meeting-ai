"""Smart Q&A over the user's meeting history.

Retrieval is deliberately simple and dependency-free: keyword scoring over
transcripts/summaries with a recency bonus, then the configured AI provider
answers from the selected excerpts only.
"""
import re
from app.core.languages import language_name
from app.services.ai.analysis import chat_with_provider, AIError  # noqa: F401  (re-exported)

_STOP = {"the", "a", "an", "is", "are", "was", "were", "what", "when", "who",
         "did", "do", "does", "in", "on", "at", "to", "of", "and", "or",
         "څه", "څوک", "کله", "چې", "او", "په", "له", "دی", "وه", "شو",
         "چه", "کی", "در", "از", "و", "است", "شد"}


def _keywords(question: str) -> list[str]:
    words = re.findall(r"[^\W_]+", (question or "").lower(), flags=re.UNICODE)
    return [w for w in words if len(w) > 2 and w not in _STOP]


def select_excerpts(meetings: list[dict], question: str, max_meetings: int = 5,
                    max_chars_per_meeting: int = 4000) -> list[dict]:
    """meetings: [{id,title,created_at,text}] newest first.
    Returns relevant excerpts [{id,title,created_at,excerpt,score}]."""
    keys = _keywords(question)
    scored = []
    for idx, m in enumerate(meetings):
        text = m.get("text") or ""
        if not text.strip():
            continue
        low = text.lower()
        score = sum(low.count(k) for k in keys)
        recency_bonus = max(0.0, 1.0 - idx * 0.05)
        total = score + (recency_bonus if score else 0)
        if keys and score == 0:
            continue
        scored.append((total, idx, m))
    if not scored and meetings:
        # No keyword hit: fall back to most recent meetings so AI can say
        # honestly whether the answer is there.
        scored = [(0.0, i, m) for i, m in enumerate(meetings[:3]) if (m.get("text") or "").strip()]
    scored.sort(key=lambda x: (-x[0], x[1]))
    out = []
    for score, _idx, m in scored[:max_meetings]:
        text = m["text"]
        excerpt = _best_window(text, keys, max_chars_per_meeting)
        out.append({"id": m["id"], "title": m.get("title", "Meeting"),
                    "created_at": m.get("created_at", ""), "excerpt": excerpt, "score": score})
    return out


def _best_window(text: str, keys: list[str], limit: int) -> str:
    if len(text) <= limit:
        return text
    low = text.lower()
    best_pos, best_hits = 0, -1
    step = max(200, limit // 2)
    for pos in range(0, len(text), step):
        window = low[pos:pos + limit]
        hits = sum(window.count(k) for k in keys)
        if hits > best_hits:
            best_hits, best_pos = hits, pos
    return text[best_pos:best_pos + limit]


async def answer_question(settings, question: str, excerpts: list[dict], language: str = "ps") -> str:
    if not excerpts:
        raise AIError("No meeting data to search yet.")
    blocks = []
    for e in excerpts:
        blocks.append(f"[Meeting #{e['id']} — {e['title']} — {e['created_at']}]\n{e['excerpt']}")
    system = (f"You answer questions about the user's past meetings, in {language_name(language)}. "
              "Use ONLY the excerpts provided. If the answer is not in them, say so honestly. "
              "Cite the meeting number like (#12) for facts you use. Be concise.")
    user = "Meeting excerpts:\n\n" + "\n\n---\n\n".join(blocks) + f"\n\nQuestion: {question}"
    return await chat_with_provider(settings, system, user)
