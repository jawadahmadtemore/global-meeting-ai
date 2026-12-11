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
        try: extra = json.loads(getattr(summary, "extra_json", "") or "{}")
        except Exception: extra = {}
        if extra.get("executive_summary"):
            lines += ["", "EXECUTIVE SUMMARY", str(extra["executive_summary"])]
        for title, key in [("RISKS", "risks"), ("UNRESOLVED ISSUES", "unresolved_issues"), ("FOLLOW-UP", "follow_up")]:
            if extra.get(key):
                lines += ["", title] + [f"- {x}" for x in extra[key]]
        if extra.get("qa"):
            lines += ["", "QUESTIONS AND ANSWERS"] + [f"Q: {i.get('question','')}  A: {i.get('answer','')}" for i in extra["qa"] if isinstance(i, dict)]
    lines += ["", "TASKS"]
    for t in getattr(meeting, "action_items", []) or []:
        lines.append(f"- {t.task}" + (f" (owner: {t.owner})" if t.owner else "") + (f" (deadline: {t.deadline})" if t.deadline else ""))
    lines += ["", "FULL TRANSCRIPT", format_transcript(getattr(meeting, "segments", []) or [])]
    return "\n".join(lines)

def export_txt(meeting, summary=None) -> bytes:
    return build_report_text(meeting, summary).encode("utf-8")

def export_pdf(meeting, summary=None) -> bytes:
    """PDF via reportlab with RTL shaping (arabic-reshaper + python-bidi).

    A Unicode font is used when found (PDF_FONT_PATH env or common system
    paths such as DejaVu Sans); without one, reportlab's Helvetica cannot
    render Pashto/Dari glyphs — DOCX/TXT always preserve RTL fully.
    """
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.enums import TA_RIGHT
    from xml.sax.saxutils import escape
    from app.reports.rtl import reshape_rtl, contains_rtl, find_unicode_font
    from app.core.config import get_settings
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, topMargin=15*mm, bottomMargin=15*mm, leftMargin=15*mm, rightMargin=15*mm,
                            title=f"Meeting Report {meeting.id}")
    styles = getSampleStyleSheet()
    font_name = "Helvetica"
    font_path = find_unicode_font(get_settings().pdf_font_path)
    if font_path:
        try:
            from reportlab.pdfbase import pdfmetrics
            from reportlab.pdfbase.ttfonts import TTFont
            pdfmetrics.registerFont(TTFont("UnicodeFont", font_path))
            font_name = "UnicodeFont"
        except Exception:
            font_name = "Helvetica"
    def styled(base, rtl=False):
        return ParagraphStyle(f"{base.name}-{'rtl' if rtl else 'ltr'}-{font_name}",
                              parent=base, fontName=font_name,
                              alignment=TA_RIGHT if rtl else base.alignment)
    story = []
    for i, line in enumerate(build_report_text(meeting, summary).splitlines()):
        if not line.strip(): story.append(Spacer(1, 4)); continue
        base = styles["Title"] if i == 0 else styles["Heading2"] if line.isupper() and len(line) < 40 else styles["BodyText"]
        story.append(Paragraph(escape(reshape_rtl(line)), styled(base, contains_rtl(line))))
    doc.build(story); return buf.getvalue()

def export_docx(meeting, summary=None) -> bytes:
    """DOCX with real RTL paragraph properties for Pashto/Dari/Arabic/Urdu lines."""
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml.ns import qn
    from app.reports.rtl import contains_rtl
    doc = Document(); doc.add_heading("GLOBAL MEETING AI — Meeting Report", level=0)
    def _rtl(par):
        par.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        pPr = par._p.get_or_add_pPr()
        bidi = pPr.makeelement(qn("w:bidi"), {}); pPr.append(bidi)
        for run in par.runs:
            rPr = run._r.get_or_add_rPr()
            rtl_el = rPr.makeelement(qn("w:rtl"), {}); rPr.append(rtl_el)
    for line in build_report_text(meeting, summary).splitlines()[1:]:
        if line.isupper() and len(line) < 40 and line.strip():
            par = doc.add_heading(line.title(), level=1)
        elif line.strip():
            par = doc.add_paragraph(line)
        else:
            continue
        if contains_rtl(line): _rtl(par)
    buf = io.BytesIO(); doc.save(buf); return buf.getvalue()
