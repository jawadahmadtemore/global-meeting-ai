import json
from datetime import datetime, timedelta, timezone
from sqlalchemy import select, func, delete, or_
from sqlalchemy.orm import selectinload
from app.models.entities import User, Meeting, TranscriptSegment, Summary, ActionItem, AuditLog, ScheduledMeeting

async def get_or_create_user(session, tg_user, default_language="en", summary_interval=5, retention=90):
    r = await session.execute(select(User).where(User.telegram_id == tg_user.id))
    u = r.scalar_one_or_none()
    if u is None:
        u = User(telegram_id=tg_user.id, username=tg_user.username or "", first_name=tg_user.first_name or "",
                 language=default_language, summary_interval_minutes=summary_interval, retention_days=retention)
        session.add(u); await session.flush()
    else:
        u.username = tg_user.username or u.username; u.first_name = tg_user.first_name or u.first_name
    return u

async def get_user_by_telegram(session, tid):
    return (await session.execute(select(User).where(User.telegram_id == tid))).scalar_one_or_none()

async def audit(session, tid, action, detail="", actor="", ip=""):
    session.add(AuditLog(telegram_id=tid or 0, action=action, detail=str(detail)[:2000], actor=actor or "", ip=ip or ""))

async def create_meeting(session, user, platform, url, title, consent, language):
    m = Meeting(user_id=user.id, platform=platform, meeting_url=url, title=title or "Meeting",
                consent_confirmed=consent, language=language, status="created")
    session.add(m); await session.flush(); return m

async def get_meeting(session, meeting_id, user_id=None):
    q = select(Meeting).where(Meeting.id == meeting_id).options(
        selectinload(Meeting.segments), selectinload(Meeting.summaries), selectinload(Meeting.action_items))
    if user_id is not None: q = q.where(Meeting.user_id == user_id)
    return (await session.execute(q)).scalar_one_or_none()

async def get_meeting_by_provider(session, provider_bot_id):
    return (await session.execute(select(Meeting).where(Meeting.provider_bot_id == provider_bot_id)
        .options(selectinload(Meeting.segments), selectinload(Meeting.user)))).scalar_one_or_none()

async def list_meetings(session, user_id, limit=20, query="", offset=0):
    q = select(Meeting).where(Meeting.user_id == user_id)
    if query:
        like = f"%{query}%"
        q = q.where(or_(Meeting.title.ilike(like), Meeting.platform.ilike(like), Meeting.status.ilike(like)))
    q = q.order_by(Meeting.created_at.desc()).limit(limit).offset(max(0, offset))
    return list((await session.execute(q)).scalars().all())

async def active_meetings(session):
    q = select(Meeting).where(Meeting.status.in_(["joining", "in_call", "recording", "processing"]))
    return list((await session.execute(q)).scalars().all())

async def add_segment(session, meeting_id, speaker, text, start, end, language=""):
    if not text or not text.strip(): return None
    seg = TranscriptSegment(meeting_id=meeting_id, speaker=speaker or "Speaker", text=text.strip(),
                            start_seconds=float(start or 0), end_seconds=float(end or 0), language=language or "")
    session.add(seg); await session.flush(); return seg

async def save_summary(session, meeting_id, kind, language, analysis: dict):
    s = Summary(meeting_id=meeting_id, kind=kind, language=language, content=analysis.get("summary", ""),
                decisions_json=json.dumps(analysis.get("decisions", []), ensure_ascii=False),
                questions_json=json.dumps(analysis.get("questions", []), ensure_ascii=False),
                key_points_json=json.dumps(analysis.get("key_points", []), ensure_ascii=False),
                extra_json=json.dumps({k: analysis.get(k, [] if k != "executive_summary" else "")
                                       for k in ("executive_summary", "risks", "unresolved_issues", "follow_up", "qa")},
                                      ensure_ascii=False))
    session.add(s)
    if kind == "final":
        await session.execute(delete(ActionItem).where(ActionItem.meeting_id == meeting_id))
        for t in analysis.get("tasks", []):
            if isinstance(t, dict) and t.get("task"):
                from app.core.scheduling import parse_deadline
                dl = str(t.get("deadline", ""))
                session.add(ActionItem(meeting_id=meeting_id, task=str(t["task"]), owner=str(t.get("owner", "")),
                                       deadline=dl, deadline_at=parse_deadline(dl)))
            elif isinstance(t, str) and t.strip():
                session.add(ActionItem(meeting_id=meeting_id, task=t.strip()))
    await session.flush(); return s

async def delete_meeting(session, meeting_id, user_id):
    m = await get_meeting(session, meeting_id, user_id)
    if not m: return False
    await session.delete(m); return True

async def cleanup_retention(session):
    """Delete meetings older than each user's retention_days. Returns count."""
    users = list((await session.execute(select(User))).scalars().all()); count = 0
    now = datetime.now(timezone.utc)
    for u in users:
        cutoff = now - timedelta(days=max(1, u.retention_days))
        old = list((await session.execute(select(Meeting).where(Meeting.user_id == u.id, Meeting.created_at < cutoff))).scalars().all())
        for m in old:
            await session.delete(m); count += 1
    return count

async def stats(session):
    return {
        "users": (await session.execute(select(func.count(User.id)))).scalar() or 0,
        "meetings": (await session.execute(select(func.count(Meeting.id)))).scalar() or 0,
        "active": (await session.execute(select(func.count(Meeting.id)).where(Meeting.status.in_(["joining","in_call","recording"])))).scalar() or 0,
        "segments": (await session.execute(select(func.count(TranscriptSegment.id)))).scalar() or 0,
    }

async def recent_users(session, limit=20):
    return list((await session.execute(select(User).order_by(User.created_at.desc()).limit(limit))).scalars().all())


# --- v1.1: schedules, Q&A data, reminders ---
async def create_schedule(session, user, platform, url, scheduled_at, consent, title="Scheduled meeting"):
    sm = ScheduledMeeting(user_id=user.id, platform=platform, meeting_url=url, title=title,
                          scheduled_at=scheduled_at, consent_confirmed=consent, status="pending")
    session.add(sm); await session.flush(); return sm

async def list_schedules(session, user_id, limit=20):
    q = (select(ScheduledMeeting).where(ScheduledMeeting.user_id == user_id,
                                        ScheduledMeeting.status == "pending")
         .order_by(ScheduledMeeting.scheduled_at.asc()).limit(limit))
    return list((await session.execute(q)).scalars().all())

async def cancel_schedule(session, schedule_id, user_id):
    sm = (await session.execute(select(ScheduledMeeting).where(
        ScheduledMeeting.id == schedule_id, ScheduledMeeting.user_id == user_id))).scalar_one_or_none()
    if not sm or sm.status != "pending":
        return False
    sm.status = "cancelled"; return True

async def due_schedules(session, now):
    q = (select(ScheduledMeeting).where(ScheduledMeeting.status == "pending",
                                        ScheduledMeeting.scheduled_at <= now)
         .order_by(ScheduledMeeting.scheduled_at.asc()))
    return list((await session.execute(q)).scalars().all())

async def qa_meetings(session, user_id, limit=30):
    """Recent meetings with summary+transcript text for Q&A retrieval."""
    meetings = await list_meetings(session, user_id, limit)
    out = []
    for m in meetings:
        full = await get_meeting(session, m.id, user_id)
        if not full:
            continue
        parts = []
        for s in full.summaries:
            if s.content:
                parts.append(s.content)
        for seg in full.segments:
            parts.append(f"{seg.speaker}: {seg.text}")
        text = "\n".join(parts).strip()
        if text:
            out.append({"id": full.id, "title": full.title,
                        "created_at": full.created_at.strftime("%Y-%m-%d") if full.created_at else "",
                        "text": text})
    return out

async def due_reminders(session, now, hours_before=24):
    """Action items whose deadline is within the reminder window, not yet reminded."""
    window_end = now + timedelta(hours=max(0, hours_before))
    q = (select(ActionItem, Meeting, User)
         .join(Meeting, ActionItem.meeting_id == Meeting.id)
         .join(User, Meeting.user_id == User.id)
         .where(ActionItem.done.is_(False), ActionItem.reminded_at.is_(None),
                ActionItem.deadline_at.is_not(None),
                ActionItem.deadline_at <= window_end,
                ActionItem.deadline_at >= now - timedelta(days=1)))
    return list((await session.execute(q)).all())


async def count_meetings(session, user_id, query=""):
    q = select(func.count(Meeting.id)).where(Meeting.user_id == user_id)
    if query:
        like = f"%{query}%"
        q = q.where(or_(Meeting.title.ilike(like), Meeting.platform.ilike(like), Meeting.status.ilike(like)))
    return (await session.execute(q)).scalar() or 0
