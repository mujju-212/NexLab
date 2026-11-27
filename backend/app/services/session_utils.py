"""Shared session scheduling helpers: ISO UTC parsing & timetable conflict detection."""

from datetime import datetime, timedelta, timezone
from app.extensions import db
from app.models.session import LabSession, _iso_z
from app.models.academic import SectionSubject, Section
from app.models.user import User


def parse_iso_to_utc(raw):
    """Parse an ISO-8601 datetime string (with 'Z', offset, or naive) into naive UTC."""
    if isinstance(raw, datetime):
        dt = raw
    else:
        s = str(raw or '').strip()
        if not s:
            raise ValueError('Empty datetime string')
        if s.endswith('Z') or s.endswith('z'):
            s = s[:-1] + '+00:00'
        dt = datetime.fromisoformat(s)
    if dt.tzinfo is not None:
        return dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


def _ss_instructor_ids(ss):
    ids = set()
    if ss and ss.instructor_id:
        ids.add(ss.instructor_id)
    if ss and ss.co_instructor_id:
        ids.add(ss.co_instructor_id)
    return ids


def find_session_conflicts(
    institution_id,
    section_subject,
    scheduled_at,
    duration_minutes,
    exclude_session_id=None,
):
    """
    Detect overlapping 'scheduled' or 'active' sessions in the same institution
    for the same section or instructor/co-instructor.
    Returns a list of conflict dicts (empty if no clash).
    """
    if not section_subject or not scheduled_at:
        return []

    dur = max(1, int(duration_minutes or 60))
    new_start = scheduled_at
    new_end = new_start + timedelta(minutes=dur)

    # Window filter (±12 hours) to avoid scanning the full history table
    win_lo = new_start - timedelta(hours=12)
    win_hi = new_end + timedelta(hours=12)

    q = (
        db.session.query(LabSession, SectionSubject)
        .join(SectionSubject, SectionSubject.id == LabSession.section_subject_id)
        .filter(
            LabSession.institution_id == institution_id,
            LabSession.status.in_(['scheduled', 'active']),
            LabSession.scheduled_at >= win_lo,
            LabSession.scheduled_at <= win_hi,
        )
    )
    if exclude_session_id:
        q = q.filter(LabSession.id != exclude_session_id)

    candidates = q.all()
    if not candidates:
        return []

    target_instrs = _ss_instructor_ids(section_subject)
    target_section = section_subject.section_id

    clashes = []
    instr_ids_needed = set()
    sec_ids_needed = set()

    for sess, ss in candidates:
        s_start = sess.scheduled_at
        if not s_start:
            continue
        s_end = s_start + timedelta(minutes=max(1, int(sess.duration_minutes or 60)))
        if not (new_start < s_end and s_start < new_end):
            continue

        shared_instrs = target_instrs & _ss_instructor_ids(ss)
        same_section = bool(target_section and ss.section_id == target_section)
        if shared_instrs:
            instr_ids_needed.update(shared_instrs)
            clashes.append(('instructor_clash', sess, ss, next(iter(shared_instrs))))
        elif same_section:
            sec_ids_needed.add(target_section)
            clashes.append(('section_clash', sess, ss, target_section))

    if not clashes:
        return []

    users_map = (
        {u.id: u for u in User.query.filter(User.id.in_(instr_ids_needed)).all()}
        if instr_ids_needed else {}
    )
    secs_map = (
        {s.id: s for s in Section.query.filter(Section.id.in_(sec_ids_needed)).all()}
        if sec_ids_needed else {}
    )

    out = []
    for ctype, sess, _ss, ref_id in clashes:
        if ctype == 'instructor_clash':
            u = users_map.get(ref_id)
            who = (u.full_name or u.email) if u else 'Instructor'
            reason = f'Instructor {who} is already booked for "{sess.title or "Lab Session"}" at this time.'
        else:
            sec = secs_map.get(ref_id)
            sname = sec.name if sec else 'Section'
            reason = f'Section {sname} already has "{sess.title or "Lab Session"}" scheduled at this time.'
        out.append({
            'type': ctype,
            'reason': reason,
            'session_id': sess.id,
            'title': sess.title or 'Lab Session',
            'scheduled_at': _iso_z(sess.scheduled_at),
            'duration_minutes': sess.duration_minutes,
        })
    return out


def compute_institution_conflicts(institution_id, instructor_id=None):
    """
    Fast sweep-line conflict detector across active/scheduled sessions.
    When instructor_id is provided, restricts to sessions where that instructor
    is primary or co-instructor.
    Returns (conflicts_list, total_sessions_scanned).
    """
    q = (
        db.session.query(LabSession, SectionSubject)
        .join(SectionSubject, SectionSubject.id == LabSession.section_subject_id)
        .filter(
            LabSession.institution_id == institution_id,
            LabSession.status.in_(['scheduled', 'active']),
            LabSession.scheduled_at.isnot(None),
        )
    )
    if instructor_id:
        q = q.filter(
            db.or_(
                SectionSubject.instructor_id == instructor_id,
                SectionSubject.co_instructor_id == instructor_id,
            )
        )

    rows = q.order_by(LabSession.scheduled_at.asc()).all()
    n = len(rows)
    if n == 0:
        return [], 0

    # Batch-load all instructors & sections once (eliminates O(N^2) DB queries)
    instr_ids = set()
    sec_ids = set()
    for _sess, ss in rows:
        instr_ids.update(_ss_instructor_ids(ss))
        if ss.section_id:
            sec_ids.add(ss.section_id)

    users_map = (
        {u.id: u for u in User.query.filter(User.id.in_(instr_ids)).all()}
        if instr_ids else {}
    )
    secs_map = (
        {s.id: s for s in Section.query.filter(Section.id.in_(sec_ids)).all()}
        if sec_ids else {}
    )

    conflicts = []
    for i in range(n):
        sess_a, ss_a = rows[i]
        start_a = sess_a.scheduled_at
        end_a = start_a + timedelta(minutes=max(1, int(sess_a.duration_minutes or 60)))
        instrs_a = _ss_instructor_ids(ss_a)

        for j in range(i + 1, n):
            sess_b, ss_b = rows[j]
            start_b = sess_b.scheduled_at
            # Since rows are sorted by scheduled_at ASC, once start_b >= end_a no further j overlaps i
            if start_b >= end_a:
                break
            end_b = start_b + timedelta(minutes=max(1, int(sess_b.duration_minutes or 60)))
            if not (start_a < end_b and start_b < end_a):
                continue

            shared_instrs = instrs_a & _ss_instructor_ids(ss_b)
            conflict_type = None
            reason = None
            if shared_instrs:
                conflict_type = 'instructor_clash'
                u = users_map.get(next(iter(shared_instrs)))
                reason = f"Instructor {(u.full_name or u.email) if u else 'Unknown'} double-booked"
            elif ss_a.section_id and ss_a.section_id == ss_b.section_id:
                conflict_type = 'section_clash'
                sec = secs_map.get(ss_a.section_id)
                reason = f"Section {sec.name if sec else 'Unknown'} scheduled in overlapping slots"

            if conflict_type:
                conflicts.append({
                    'type': conflict_type,
                    'reason': reason,
                    'session_1': {
                        'id': sess_a.id,
                        'title': sess_a.title or 'Lab Session',
                        'scheduled_at': _iso_z(sess_a.scheduled_at),
                    },
                    'session_2': {
                        'id': sess_b.id,
                        'title': sess_b.title or 'Lab Session',
                        'scheduled_at': _iso_z(sess_b.scheduled_at),
                    },
                })

    return conflicts, n
