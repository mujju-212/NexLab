"""
Instructor management endpoints — Tier 1:

/interventions          F1  — record + track actions on at-risk students
/mastery-heatmap        F2  — class-wide students × concepts matrix
/announce               F3  — instructor announcements to their own sections
/extensions             F4  — per-student deadline relief + excused absences
/interventions/due      F1  — open interventions with follow_up reached
"""
from flask import Blueprint, request, jsonify, g
from app.auth.utils import require_role
from app.extensions import db, socketio
from app.models.user import User
from app.models.knowledge import ConceptMastery
from app.models.feedback import Notification
from app.models.academic import SectionSubject, Section, SectionStudent
from app.models.experiment import Experiment, ContentModule, ContentProgress
from app.models.intervention import Intervention, Extension
from sqlalchemy import func, or_
from datetime import datetime, timezone
from app.services.session_utils import parse_iso_to_utc

mgmt_bp = Blueprint('instructor_mgmt', __name__)

# One vocabulary for every surface that can log an intervention: the class
# Interventions tab, the Student 360 drawer and the analytics API. The drawer
# used to send '1_on_1_review' and friends, which this endpoint rejected with 400
# while /api/analytics/interventions stored them unvalidated — same table, two
# vocabularies, unlabelable rows in the list.
VALID_ACTIONS = (
    'talked_to_student', 'extended_deadline', 're_graded', 'contacted_guardian',
    'tutoring', 'resources_shared', 'other',
    '1_on_1_review', 'practice_assignment', 'peer_tutoring', 'counseling',
    'deadline_extension',
)
VALID_OUTCOMES = ('open', 'improved', 'no_change', 'worsened')


def _parse_datetime_utc(raw, date_only_eod=False):
    """Parse ISO datetime or YYYY-MM-DD into naive UTC datetime."""
    s = str(raw or '').strip()
    if not s:
        raise ValueError('Empty datetime string')
    if date_only_eod and len(s) == 10 and s[4] == '-' and s[7] == '-':
        dt = datetime.strptime(s, '%Y-%m-%d')
        return dt.replace(hour=23, minute=59, second=59, microsecond=0)
    return parse_iso_to_utc(s)


def _emit_notification_to_users(recipients, notif_type, title, message):
    """Emit SocketIO new_notification to each user's personal room."""
    payload = {
        'type': notif_type,
        'title': title,
        'message': (message or '')[:200],
        'timestamp': datetime.utcnow().isoformat() + 'Z',
    }
    for uid in recipients:
        try:
            socketio.emit('new_notification', payload, room=f"user_{uid}")
        except Exception:
            pass


def _instructor_ss_query():
    q = SectionSubject.query.filter_by(institution_id=g.institution_id)
    if g.role != 'institution_admin':
        q = q.filter(or_(
            SectionSubject.instructor_id == g.user_id,
            SectionSubject.co_instructor_id == g.user_id,
        ))
    return q


def _my_ss_ids():
    return [ss.id for ss in _instructor_ss_query().all()]


def _my_subject_ids():
    return list({ss.subject_id for ss in _instructor_ss_query().all() if ss.subject_id})


def _can_access_experiment(exp):
    """True if caller is admin, experiment owner, or instructor/co-instructor on a SectionSubject for the experiment's subject."""
    if not exp:
        return False
    if g.role == 'institution_admin':
        return True
    if exp.instructor_id == g.user_id:
        return True
    if exp.subject_id and exp.subject_id in set(_my_subject_ids()):
        return True
    return False


def _my_accessible_experiment_ids():
    subj_ids = _my_subject_ids()
    conds = [Experiment.instructor_id == g.user_id]
    if subj_ids:
        conds.append(Experiment.subject_id.in_(subj_ids))
    return [e.id for e in Experiment.query.filter(
        Experiment.institution_id == g.institution_id,
        or_(*conds),
    ).all()]


def _my_students():
    """All students in the instructor's sections (id → User)."""
    my_ss = _instructor_ss_query().all()
    section_ids = [ss.section_id for ss in my_ss]
    if not section_ids:
        return {}, []
    enrollments = SectionStudent.query.filter(
        SectionStudent.section_id.in_(section_ids)).all()
    ids = list({e.student_id for e in enrollments})
    users = {u.id: u for u in User.query.filter(User.id.in_(ids)).all()} if ids else {}
    return users, ids


# ══════════════════════════════════════════════════════════════════════════════
# F1 — Interventions
# ══════════════════════════════════════════════════════════════════════════════

@mgmt_bp.route('/interventions', methods=['GET'])
@require_role('instructor', 'institution_admin')
def list_interventions():
    """Interventions for my students (including co-instructed sections). ?status=open|resolved, ?student_id=…"""
    users, ids = _my_students()
    q = Intervention.query.filter(
        Intervention.institution_id == g.institution_id,
        Intervention.student_id.in_(ids) if ids else db.false(),
    )
    status = request.args.get('status')
    if status == 'open':
        q = q.filter(Intervention.outcome == 'open')
    elif status == 'resolved':
        q = q.filter(Intervention.outcome != 'open')
    student_id = request.args.get('student_id')
    if student_id:
        q = q.filter(Intervention.student_id == student_id)

    rows = q.order_by(Intervention.created_at.desc()).limit(200).all()
    return jsonify({'interventions': [r.to_dict() for r in rows],
                    'my_students': sorted(u.full_name for u in users.values())}), 200


@mgmt_bp.route('/interventions', methods=['POST'])
@require_role('instructor', 'institution_admin')
def create_intervention():
    """
    Record an action on a struggling student.
    Body: {student_id, action_type, note?, follow_up_at?, notify_student?, notification_title?}
    """
    data = request.get_json(silent=True) or {}
    student_id = data.get('student_id')
    action_type = data.get('action_type')

    _, ids = _my_students()
    if student_id not in ids:
        return jsonify({'error': 'That student is not in your sections.'}), 403
    if action_type not in VALID_ACTIONS:
        return jsonify({'error': f'action_type must be one of: {", ".join(VALID_ACTIONS)}'}), 400

    follow_up_at = None
    if data.get('follow_up_at'):
        try:
            follow_up_at = _parse_datetime_utc(data['follow_up_at'], date_only_eod=True)
        except ValueError:
            return jsonify({'error': 'Invalid follow_up_at; use an ISO datetime'}), 400
        if follow_up_at <= datetime.utcnow():
            return jsonify({'error': 'follow_up_at must be in the future'}), 400

    note_text = (data.get('note') or '').strip() or None
    row = Intervention(
        institution_id=g.institution_id,
        student_id=student_id,
        created_by=g.user_id,
        action_type=action_type,
        note=note_text,
        follow_up_at=follow_up_at,
        outcome='open',
    )
    db.session.add(row)

    notified = False
    if data.get('notify_student'):
        title = (data.get('notification_title') or 'Instructor Follow-Up Notice').strip()[:200]
        body = note_text or 'Your instructor has sent you a follow-up notice. Please check in regarding your recent lab activity.'
        db.session.add(Notification(
            user_id=student_id,
            type='alert',
            title=title,
            message=body[:500],
        ))
        notified = True

    db.session.commit()
    return jsonify({'intervention': row.to_dict(), 'notified': notified}), 201


@mgmt_bp.route('/interventions/bulk', methods=['POST'])
@require_role('instructor', 'institution_admin')
def create_interventions_bulk():
    """
    Record an intervention (and optionally send a student notification) for multiple
    students in the instructor's sections in one transaction.
    Body: {student_ids: [...], action_type, note?, notify_student?, notification_title?}
    """
    data = request.get_json(silent=True) or {}
    raw_ids = data.get('student_ids')
    if not isinstance(raw_ids, list) or not raw_ids:
        return jsonify({'error': 'student_ids must be a non-empty list.'}), 400
    action_type = data.get('action_type')
    if action_type not in VALID_ACTIONS:
        return jsonify({'error': f'action_type must be one of: {", ".join(VALID_ACTIONS)}'}), 400

    _, my_ids = _my_students()
    allowed = set(my_ids)
    # Deduplicate while preserving order; cap batch size
    target_ids = list(dict.fromkeys(str(sid) for sid in raw_ids if sid))[:200]
    valid_ids = [sid for sid in target_ids if sid in allowed]
    skipped_ids = [sid for sid in target_ids if sid not in allowed]
    if not valid_ids:
        return jsonify({'error': 'None of the specified students are in your sections.'}), 403

    note_text = (data.get('note') or '').strip() or None
    notify = bool(data.get('notify_student', True))
    title = (data.get('notification_title') or 'Attendance & Lab Follow-Up').strip()[:200]
    body = note_text or 'Your instructor has sent you an attendance and lab follow-up notice.'

    created_rows = []
    for sid in valid_ids:
        row = Intervention(
            institution_id=g.institution_id,
            student_id=sid,
            created_by=g.user_id,
            action_type=action_type,
            note=note_text,
            outcome='open',
        )
        db.session.add(row)
        created_rows.append(row)
        if notify:
            db.session.add(Notification(
                user_id=sid,
                type='alert',
                title=title,
                message=body[:500],
            ))

    db.session.commit()
    return jsonify({
        'created': len(created_rows),
        'notified': len(created_rows) if notify else 0,
        'skipped': len(skipped_ids),
        'interventions': [r.to_dict() for r in created_rows],
    }), 201


@mgmt_bp.route('/interventions/<row_id>/outcome', methods=['PATCH'])
@require_role('instructor', 'institution_admin')
def set_outcome(row_id):
    """Close the loop: did it improve? Body: {outcome, outcome_note?}"""
    row = Intervention.query.filter_by(
        id=row_id, institution_id=g.institution_id).first()
    if not row:
        return jsonify({'error': 'Intervention not found.'}), 404
    if g.role == 'instructor' and row.created_by != g.user_id:
        _, my_ids = _my_students()
        if row.student_id not in set(my_ids):
            return jsonify({'error': 'Not your intervention.'}), 403

    data = request.get_json(silent=True) or {}
    outcome = data.get('outcome')
    if outcome not in VALID_OUTCOMES:
        return jsonify({'error': f'outcome must be one of: {", ".join(VALID_OUTCOMES)}'}), 400

    row.outcome = outcome
    row.outcome_note = (data.get('outcome_note') or '').strip() or None
    row.resolved_at = datetime.utcnow() if outcome != 'open' else None
    db.session.commit()
    return jsonify({'intervention': row.to_dict()}), 200


@mgmt_bp.route('/interventions/due', methods=['GET'])
@require_role('instructor', 'institution_admin')
def due_interventions():
    """Open interventions whose follow-up date has arrived — powers the
    attention panel's follow-up reminder."""
    now = datetime.utcnow()
    _, ids = _my_students()
    q = Intervention.query.filter(
        Intervention.institution_id == g.institution_id,
        Intervention.student_id.in_(ids) if ids else db.false(),
        Intervention.outcome == 'open',
        Intervention.follow_up_at.isnot(None),
        Intervention.follow_up_at <= now,
    )
    rows = q.order_by(Intervention.follow_up_at.asc()).limit(50).all()
    return jsonify({'due': [r.to_dict() for r in rows]}), 200


# ══════════════════════════════════════════════════════════════════════════════
# F2 — Class concept-mastery heatmap (students × concepts)
# ══════════════════════════════════════════════════════════════════════════════

@mgmt_bp.route('/mastery-heatmap', methods=['GET'])
@require_role('instructor', 'institution_admin')
def mastery_heatmap():
    """
    Aggregate ConceptMastery for every student in my sections → matrix.
    Returns students (rows), concepts (columns, weakest-first), values 0–100,
    per-concept class averages, and flagged weak cells (< threshold).
    """
    users, ids = _my_students()
    if not ids:
        return jsonify({'students': [], 'concepts': [], 'values': [],
                        'concept_avgs': [], 'threshold': 40}), 200

    threshold = request.args.get('threshold', 40, type=int)
    threshold = max(0, min(threshold, 100))

    rows = ConceptMastery.query.filter(
        ConceptMastery.institution_id == g.institution_id,
        ConceptMastery.student_id.in_(ids),
    ).all()

    # Group once into dicts instead of O(N*M) nested scan
    by_concept = {}
    by_student_concept = {}
    for r in rows:
        score = r.mastery_score or 0
        by_concept.setdefault(r.concept, []).append(score)
        by_student_concept[(r.student_id, r.concept)] = round(score, 1)
    concepts = sorted(
        by_concept.keys(),
        key=lambda c: sum(by_concept[c]) / len(by_concept[c]),
    )

    students_out = []
    values = []
    weak_flags = []   # {student_id, concept, mastery}
    for sid in sorted(ids, key=lambda s: users.get(s).full_name if s in users else s):
        u = users.get(sid)
        if not u:
            continue
        row_list = [by_student_concept.get((sid, c)) for c in concepts]
        values.append({'student_id': sid, 'values': row_list})
        students_out.append({'student_id': sid, 'full_name': u.full_name,
                             'roll_number': u.roll_number})
        for c, v in zip(concepts, row_list):
            if v is not None and v < threshold:
                weak_flags.append({'student_id': sid, 'concept': c, 'mastery': v})

    concept_avgs = [
        {'concept': c,
         'avg': round(sum(by_concept[c]) / len(by_concept[c]), 1),
         'students': len(by_concept[c])}
        for c in concepts
    ]

    return jsonify({
        'students': students_out,
        'concepts': concepts,
        'values': values,
        'concept_avgs': concept_avgs,
        'weak_flags': weak_flags,
        'threshold': threshold,
    }), 200


# ══════════════════════════════════════════════════════════════════════════════
# F3 — Instructor announcements (own sections only)
# ══════════════════════════════════════════════════════════════════════════════

@mgmt_bp.route('/announcements', methods=['POST'])
@require_role('instructor')
def instructor_announce():
    """
    Create an announcement for students of ONE of my section-subjects:
    supports send immediately, save as draft, schedule, priority, category, pin, and attachments.
    """
    from app.models.announcement import Announcement
    from app.institution.announcements import (
        _VALID_PRIORITIES, _VALID_CATEGORIES, _validate_attachment_url, _emit_announcement_to_users
    )
    from app.services.session_utils import parse_iso_to_utc

    data = request.get_json(silent=True) or {}
    title_raw = data.get('title')
    message_raw = data.get('message')
    ss_id = data.get('section_subject_id')
    status = data.get('status', 'sent')
    priority = data.get('priority', 'normal')
    category = data.get('category', 'general')
    is_pinned = bool(data.get('is_pinned', False))

    if status not in ('sent', 'scheduled', 'draft'):
        return jsonify({'error': 'status must be sent, scheduled, or draft.'}), 400
    if priority not in _VALID_PRIORITIES:
        return jsonify({'error': 'priority must be normal, important, or urgent.'}), 400
    if category not in _VALID_CATEGORIES:
        return jsonify({'error': 'category is not supported.'}), 400
    if not isinstance(title_raw, str) or (message_raw is not None and not isinstance(message_raw, str)):
        return jsonify({'error': 'title and message must be text.'}), 400
    title = title_raw.strip()
    message = (message_raw or '').strip()

    if not title or not ss_id:
        return jsonify({'error': 'section_subject_id and title are required.'}), 400
    if status != 'draft' and not message:
        return jsonify({'error': 'message is required to send or schedule an announcement.'}), 400
    if len(title) > 255 or len(message) > 20_000:
        return jsonify({'error': 'Title must be 255 characters or fewer and message 20,000 characters or fewer.'}), 400

    ss = SectionSubject.query.filter(
        SectionSubject.id == ss_id,
        SectionSubject.institution_id == g.institution_id,
        or_(SectionSubject.instructor_id == g.user_id,
            SectionSubject.co_instructor_id == g.user_id),
    ).first()
    if not ss:
        return jsonify({'error': 'That section-subject is not assigned to you.'}), 403

    attachment_name = data.get('attachment_name') or None
    attachment_url, att_err = _validate_attachment_url(data.get('attachment_url'))
    if att_err:
        return jsonify({'error': att_err}), 400
    attachment_size = data.get('attachment_size') or None

    enrolled = list({e.student_id for e in
                     SectionStudent.query.filter_by(section_id=ss.section_id).all()})
    if status in ('sent', 'scheduled') and not enrolled:
        return jsonify({'error': 'No students enrolled in this section yet.'}), 400

    send_at = None
    sent_at = None
    reach_count = 0
    if status == 'scheduled':
        send_at_raw = data.get('send_at')
        if not send_at_raw:
            return jsonify({'error': 'send_at datetime is required for scheduled announcements.'}), 400
        send_at = parse_iso_to_utc(send_at_raw)
        if not send_at:
            return jsonify({'error': 'Invalid send_at format, use ISO datetime.'}), 400
        if send_at <= datetime.utcnow():
            status = 'sent'
            sent_at = datetime.utcnow()
            reach_count = len(enrolled)
    elif status == 'sent':
        sent_at = datetime.utcnow()
        reach_count = len(enrolled)

    announcement = Announcement(
        institution_id=g.institution_id,
        author_id=g.user_id,
        author_role='instructor',
        title=title,
        message=message,
        priority=priority,
        category=category,
        is_pinned=is_pinned,
        target='custom',
        section_id=ss.section_id,
        section_subject_id=ss.id,
        attachment_name=attachment_name,
        attachment_url=attachment_url,
        attachment_size=attachment_size,
        status=status,
        send_at=send_at,
        sent_at=sent_at,
        reach_count=reach_count,
        views_count=0,
        likes_count=0,
    )
    db.session.add(announcement)
    if status == 'sent':
        for sid in enrolled:
            db.session.add(Notification(user_id=sid, type='announcement', title=title, message=message[:200]))
    db.session.commit()

    if status == 'sent':
        _emit_announcement_to_users(announcement, enrolled, author_label='Your Instructor')
        _emit_notification_to_users(enrolled, 'announcement', title, message)

    from app.institution.audit import write_audit
    write_audit(g.user_id, g.institution_id, 'instructor_announcement',
                'announcement', announcement.id, f'"{title}" ({status}) for {len(enrolled)} students')
    return jsonify({'sent_to': reach_count, 'announcement': announcement.to_dict(current_user_id=g.user_id)}), 201


@mgmt_bp.route('/announcements/<announcement_id>', methods=['PATCH'])
@require_role('instructor')
def update_instructor_announcement(announcement_id):
    """Edit, pin/unpin, publish a draft, or reschedule an instructor's own announcement."""
    from app.models.announcement import Announcement
    from app.institution.announcements import (
        _VALID_PRIORITIES, _VALID_CATEGORIES, _validate_attachment_url,
        _cleanup_attachment_file, _emit_announcement_to_users
    )
    from app.services.session_utils import parse_iso_to_utc

    ann = Announcement.query.filter_by(
        id=announcement_id, institution_id=g.institution_id, author_id=g.user_id
    ).first_or_404()
    data = request.get_json(silent=True) or {}
    old_url = ann.attachment_url

    if 'title' in data:
        if not isinstance(data['title'], str) or not data['title'].strip():
            return jsonify({'error': 'Title must be a non-empty string.'}), 400
        ann.title = data['title'].strip()
    if 'message' in data:
        if not isinstance(data['message'], str):
            return jsonify({'error': 'Message must be text.'}), 400
        ann.message = data['message'].strip()
    if 'priority' in data:
        if data['priority'] not in _VALID_PRIORITIES:
            return jsonify({'error': 'priority must be normal, important, or urgent.'}), 400
        ann.priority = data['priority']
    if 'category' in data:
        if data['category'] not in _VALID_CATEGORIES:
            return jsonify({'error': 'category is not supported.'}), 400
        ann.category = data['category']
    if 'is_pinned' in data:
        ann.is_pinned = bool(data['is_pinned'])
    if 'section_subject_id' in data and data['section_subject_id']:
        ss = SectionSubject.query.filter(
            SectionSubject.id == data['section_subject_id'],
            SectionSubject.institution_id == g.institution_id,
            or_(SectionSubject.instructor_id == g.user_id,
                SectionSubject.co_instructor_id == g.user_id),
        ).first()
        if not ss:
            return jsonify({'error': 'That section-subject is not assigned to you.'}), 403
        ann.section_id = ss.section_id
        ann.section_subject_id = ss.id
    if 'attachment_name' in data:
        ann.attachment_name = data['attachment_name'] or None
    if 'attachment_url' in data:
        clean_url, att_err = _validate_attachment_url(data['attachment_url'])
        if att_err:
            db.session.rollback()
            return jsonify({'error': att_err}), 400
        ann.attachment_url = clean_url
    if 'attachment_size' in data:
        ann.attachment_size = data['attachment_size'] or None

    new_status = data.get('status')
    if new_status is not None and new_status not in ('sent', 'scheduled', 'draft'):
        db.session.rollback()
        return jsonify({'error': 'status must be sent, scheduled, or draft.'}), 400
    if ann.status == 'sent' and new_status in ('draft', 'scheduled'):
        db.session.rollback()
        return jsonify({'error': 'Cannot revert a sent announcement back to draft or scheduled.'}), 400
    effective_status = new_status or ann.status
    if effective_status == 'scheduled' and 'send_at' in data:
        try:
            parsed_dt = parse_iso_to_utc(data.get('send_at'))
        except ValueError:
            db.session.rollback()
            return jsonify({'error': 'Invalid send_at format, use ISO datetime.'}), 400
        if not parsed_dt:
            db.session.rollback()
            return jsonify({'error': 'Invalid send_at format, use ISO datetime.'}), 400
        if parsed_dt <= datetime.utcnow():
            db.session.rollback()
            return jsonify({'error': 'send_at must be in the future for scheduled announcements.'}), 400
        ann.send_at = parsed_dt

    emit_to = None
    if new_status and new_status != ann.status:
        if new_status == 'sent':
            enrolled = list({e.student_id for e in
                             SectionStudent.query.filter_by(section_id=ann.section_id).all()}) if ann.section_id else []
            if not enrolled:
                db.session.rollback()
                return jsonify({'error': 'No students enrolled in this section yet.'}), 400
            ann.status = 'sent'
            ann.sent_at = datetime.utcnow()
            ann.reach_count = len(enrolled)
            for sid in enrolled:
                db.session.add(Notification(user_id=sid, type='announcement', title=ann.title, message=(ann.message or '')[:200]))
            emit_to = enrolled
        elif new_status == 'scheduled':
            if not ann.send_at:
                db.session.rollback()
                return jsonify({'error': 'send_at datetime is required for scheduled announcements.'}), 400
            if ann.send_at <= datetime.utcnow():
                db.session.rollback()
                return jsonify({'error': 'send_at must be in the future for scheduled announcements.'}), 400
            ann.status = 'scheduled'
        elif new_status == 'draft':
            ann.status = 'draft'

    ann.updated_at = datetime.utcnow()
    db.session.commit()

    if emit_to is not None:
        _emit_announcement_to_users(ann, emit_to, author_label='Your Instructor')
        _emit_notification_to_users(emit_to, 'announcement', ann.title, ann.message or '')
    if old_url and old_url != ann.attachment_url:
        _cleanup_attachment_file(old_url)

    return jsonify({'announcement': ann.to_dict(current_user_id=g.user_id)}), 200


@mgmt_bp.route('/announcements/<announcement_id>', methods=['DELETE'])
@require_role('instructor')
def delete_instructor_announcement(announcement_id):
    """Delete an announcement authored by this instructor."""
    from app.models.announcement import Announcement
    from app.institution.announcements import _cleanup_attachment_file

    ann = Announcement.query.filter_by(
        id=announcement_id, institution_id=g.institution_id, author_id=g.user_id
    ).first_or_404()
    title = ann.title
    old_url = ann.attachment_url
    db.session.delete(ann)
    db.session.commit()
    if old_url:
        _cleanup_attachment_file(old_url)
    return jsonify({'message': f'Announcement "{title}" deleted successfully'}), 200


@mgmt_bp.route('/announcements/recipients', methods=['GET'])
@require_role('instructor')
def announcement_recipients():
    """My section-subjects with headcounts — powers the dropdown."""
    from app.models.subject import Subject
    my_ss = SectionSubject.query.filter(
        SectionSubject.institution_id == g.institution_id,
        or_(SectionSubject.instructor_id == g.user_id,
            SectionSubject.co_instructor_id == g.user_id),
    ).all()
    # Perf pass: was 3 queries (section, subject, count) per section-subject.
    sec_ids = {ss.section_id for ss in my_ss if ss.section_id}
    subj_ids = {ss.subject_id for ss in my_ss if ss.subject_id}
    sections = {s.id: s for s in Section.query.filter(
        Section.id.in_(sec_ids)).all()} if sec_ids else {}
    subjects = {s.id: s for s in Subject.query.filter(
        Subject.id.in_(subj_ids)).all()} if subj_ids else {}
    counts = dict(db.session.query(
        SectionStudent.section_id, func.count(SectionStudent.student_id)
    ).filter(SectionStudent.section_id.in_(sec_ids)
    ).group_by(SectionStudent.section_id).all()) if sec_ids else {}
    out = []
    for ss in my_ss:
        section = sections.get(ss.section_id)
        subject = subjects.get(ss.subject_id)
        out.append({
            'section_subject_id': ss.id,
            'subject_name': subject.name if subject else '—',
            'section_name': section.name if section else '—',
            'student_count': counts.get(ss.section_id, 0),
        })
    return jsonify({'recipients': out}), 200


# ══════════════════════════════════════════════════════════════════════════════
# F4 — Extensions & excused absences
# ══════════════════════════════════════════════════════════════════════════════

@mgmt_bp.route('/extensions', methods=['GET'])
@require_role('instructor', 'institution_admin')
def list_extensions():
    """Extensions granted for one of my experiments (including co-instructed sections). ?experiment_id=…"""
    from app.models.session import LabSession
    exp_id = request.args.get('experiment_id')
    q = Extension.query.filter_by(institution_id=g.institution_id)
    if exp_id:
        exp = Experiment.query.filter_by(
            id=exp_id, institution_id=g.institution_id).first()
        if not exp:
            return jsonify({'error': 'Experiment not found.'}), 404
        if not _can_access_experiment(exp):
            return jsonify({'error': 'That experiment is not yours.'}), 403
        q = q.filter(Extension.experiment_id == exp_id)
    else:
        if g.role == 'instructor':
            my_exp_ids = _my_accessible_experiment_ids()
            q = q.filter(Extension.experiment_id.in_(my_exp_ids)) if my_exp_ids else q.filter(db.false())
    rows = q.order_by(Extension.created_at.desc()).limit(200).all()

    # Lookup original catch-up deadline per experiment in bulk
    exp_ids = list({r.experiment_id for r in rows if r.experiment_id})
    orig_deadlines = {}
    if exp_ids:
        sess_rows = LabSession.query.filter(
            LabSession.institution_id == g.institution_id,
            LabSession.experiment_id.in_(exp_ids),
            LabSession.catchup_deadline.isnot(None),
        ).order_by(LabSession.catchup_deadline.desc()).all()
        for s in sess_rows:
            if s.experiment_id not in orig_deadlines:
                orig_deadlines[s.experiment_id] = s.catchup_deadline

    return jsonify({
        'extensions': [r.to_dict(original_deadline=orig_deadlines.get(r.experiment_id)) for r in rows]
    }), 200


@mgmt_bp.route('/extensions', methods=['POST'])
@require_role('instructor', 'institution_admin')
def grant_extension():
    """
    Grant deadline relief for one (student, experiment).
    Body: {student_id, experiment_id, extension_until, reason?, excused?}
    extension_until must be in the future. Existing row for the pair is
    replaced (latest grant wins).
    """
    from app.models.session import LabSession
    data = request.get_json(silent=True) or {}
    student_id = data.get('student_id')
    experiment_id = data.get('experiment_id')

    exp = Experiment.query.filter_by(
        id=experiment_id, institution_id=g.institution_id).first()
    if not exp:
        return jsonify({'error': 'Experiment not found.'}), 404
    if not _can_access_experiment(exp):
        return jsonify({'error': 'That experiment is not yours.'}), 403

    _, ids = _my_students()
    if student_id not in ids:
        return jsonify({'error': 'That student is not in your sections.'}), 403

    try:
        until = _parse_datetime_utc(data.get('extension_until', ''), date_only_eod=True)
    except ValueError:
        return jsonify({'error': 'extension_until is required (ISO datetime)'}), 400
    if until <= datetime.utcnow():
        return jsonify({'error': 'extension_until must be in the future'}), 400

    # Latest grant wins — replace any previous one for the pair
    Extension.query.filter_by(
        student_id=student_id, experiment_id=experiment_id).delete()

    row = Extension(
        institution_id=g.institution_id,
        student_id=student_id,
        experiment_id=experiment_id,
        granted_by=g.user_id,
        reason=(data.get('reason') or '').strip() or None,
        extension_until=until,
        excused=bool(data.get('excused', False)),
    )
    db.session.add(row)

    # Notify the student atomically with the extension grant
    db.session.add(Notification(
        user_id=student_id,
        type='alert',
        title='Deadline extension granted',
        message=(f'Your deadline for "{exp.title}" was extended to '
                 f'{until.strftime("%d %b %Y, %H:%M")}.'
                 + (f' Reason: {row.reason}' if row.reason else '')),
    ))
    db.session.commit()

    orig_sess = LabSession.query.filter(
        LabSession.institution_id == g.institution_id,
        LabSession.experiment_id == experiment_id,
        LabSession.catchup_deadline.isnot(None),
    ).order_by(LabSession.catchup_deadline.desc()).first()
    orig_dl = orig_sess.catchup_deadline if orig_sess else None

    return jsonify({'extension': row.to_dict(original_deadline=orig_dl)}), 201


@mgmt_bp.route('/extensions/<row_id>', methods=['DELETE'])
@require_role('instructor', 'institution_admin')
def revoke_extension(row_id):
    row = Extension.query.filter_by(
        id=row_id, institution_id=g.institution_id).first()
    if not row:
        return jsonify({'error': 'Extension not found.'}), 404
    exp = Experiment.query.get(row.experiment_id)
    if g.role == 'instructor' and exp and not _can_access_experiment(exp):
        return jsonify({'error': 'That experiment is not yours.'}), 403
    db.session.delete(row)
    db.session.commit()
    return jsonify({'message': 'Extension revoked.'}), 200
