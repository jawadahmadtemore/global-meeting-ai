import io, json
from app.services.ai.analysis import format_transcript

def _loads(v):
    try: return json.loads(v or "[]")
    except Exception: return []

def build_report_text(meeting, summary=None) -> str:
    lines = [f"GLOBAL MEETING AI — Meeting Report", f"Title: {meeting.title}",
             f"Platform: {meeting.platform}", f"Status: {meeting.status}",
             f"Date: {meeting.created_at}", f"Language: {meeting.detected_language or meeting.language}", ""]
    if summary:
        lines += ["SUMMARY", summary.content or "", "", "KEY POINTS"] + [f"- {x}" for x in _loads(summary.key_points_json)]
        lines += ["", "DECISIONS"] + [f"- {x}" for x in _loads(summary.decisions_json)]
        lines += ["", "QUESTIONS"] + [f"- {x}" for x in _loads(summary.questions_json)]
    lines += ["", "TASKS"]
    for t in getattr(meeting, "action_items", []) or []:
        lines.append(f"- {t.task}" + (f" (owner: {t.owner})" if t.owner else "") + (f" (deadline: {t.deadline})" if t.deadline else ""))
    lines += ["", "FULL TRANSCRIPT", format_transcript(getattr(meeting, "segments", []) or [])]
    return "\n".join(lines)

def export_txt(meeting, summary=None) -> bytes:
    return build_report_text(meeting, summary).encode("utf-8")

def export_pdf(meeting, summary=None) -> bytes:
    """PDF via reportlab. Note: reportlab has limited RTL shaping for
    Pashto/Dari/Arabic/Urdu; text is included but may render imperfectly.
    DOCX/TXT preserve RTL text fully."""
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
    from reportlab.lib.styles import getSampleStyleSheet
    from xml.sax.saxutils import escape
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, topMargin=15*mm, bottomMargin=15*mm, leftMargin=15*mm, rightMargin=15*mm,
                            title=f"Meeting Report {meeting.id}")
    styles = getSampleStyleSheet(); story = []
    for i, line in enumerate(build_report_text(meeting, summary).splitlines()):
        if not line.strip(): story.append(Spacer(1, 4)); continue
        style = styles["Title"] if i == 0 else styles["Heading2"] if line.isupper() and len(line) < 40 else styles["BodyText"]
        story.append(Paragraph(escape(line), style))
    doc.build(story); return buf.getvalue()

def export_docx(meeting, summary=None) -> bytes:
    from docx import Document
    doc = Document(); doc.add_heading("GLOBAL MEETING AI — Meeting Report", level=0)
    for line in build_report_text(meeting, summary).splitlines()[1:]:
        if line.isupper() and len(line) < 40 and line.strip(): doc.add_heading(line.title(), level=1)
        elif line.strip(): doc.add_paragraph(line)
    buf = io.BytesIO(); doc.save(buf); return buf.getvalue()
