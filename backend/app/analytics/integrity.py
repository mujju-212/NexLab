"""
Integrity Confidence Engine
Combines discrete ProctorEvents, plagiarism similarity flags, and code progression
anomalies into an explainable Integrity Confidence Score (0–100) and review queue.
"""
from datetime import datetime
from typing import Dict, Any, List, Optional
from collections import defaultdict
from sqlalchemy import or_, desc
from app.extensions import db
from app.models.user import User
from app.models.proctor_event import ProctorEvent
from app.models.feedback import PlagiarismFlag
from app.models.submission import CodeAttempt
from app.models.session import LabSession
from app.analytics.scope import resolve_scope_entities


def compute_integrity_confidence(
    student_id: str,
    session_id: Optional[str] = None,
    institution_id: Optional[str] = None,
    include_counterpart_pii: bool = True,
) -> Dict[str, Any]:
    """
    Computes integrity confidence score (0–100, 100 = completely trustworthy)
    for a student, evaluating violation density, plagiarism, and code anomalies.
    """
    user = User.query.get(student_id)
    iid = institution_id or (user.institution_id if user else None)

    # 1. Discrete Proctor Events
    pe_query = ProctorEvent.query.filter_by(student_id=student_id)
    if session_id:
        pe_query = pe_query.filter_by(session_id=session_id)
    if iid:
        pe_query = pe_query.filter_by(institution_id=iid)

    events = pe_query.order_by(ProctorEvent.recorded_at.desc()).all()

    violation_counts = defaultdict(int)
    severity_counts = {'high': 0, 'medium': 0, 'low': 0}
    timeline = []

    for ev in events:
        v_type = ev.event_type or 'unknown'
        sev = (ev.severity or 'low').lower()
        if sev not in severity_counts:
            sev = 'low'
        violation_counts[v_type] += 1
        severity_counts[sev] += 1

        timeline.append({
            'id': ev.id,
            'session_id': ev.session_id,
            'event_type': v_type,
            'severity': sev,
            'payload': ev.payload or {},
            'recorded_at': ev.recorded_at.isoformat() if ev.recorded_at else None,
        })

    # 2. Plagiarism Flags
    plag_query = PlagiarismFlag.query.filter(
        or_(
            PlagiarismFlag.student_a_id == student_id,
            PlagiarismFlag.student_b_id == student_id,
        )
    )
    if session_id:
        plag_query = plag_query.filter_by(session_id=session_id)
    if iid:
        plag_query = plag_query.filter_by(institution_id=iid)

    plag_rows = plag_query.all()
    plag_flags = []
    max_plagiarism_similarity = 0.0

    other_ids = list({
        (pf.student_b_id if pf.student_a_id == student_id else pf.student_a_id)
        for pf in plag_rows
    })
    other_users_map = {
        u.id: u for u in User.query.filter(User.id.in_(other_ids)).all()
    } if other_ids else {}

    exp_ids = list({pf.experiment_id for pf in plag_rows if pf.experiment_id})
    exp_map = {}
    if exp_ids:
        from app.models.experiment import Experiment
        exp_map = {e.id: e.title for e in Experiment.query.filter(Experiment.id.in_(exp_ids)).all()}

    for pf in plag_rows:
        sim = float(pf.similarity_pct or 0.0)
        if sim > max_plagiarism_similarity and pf.status != 'cleared':
            max_plagiarism_similarity = sim
        other_id = pf.student_b_id if pf.student_a_id == student_id else pf.student_a_id
        other_user = other_users_map.get(other_id)
        flag_item = {
            'id': pf.id,
            'similarity_pct': sim,
            'status': pf.status,
            'detected_at': pf.detected_at.isoformat() if pf.detected_at else None,
            'experiment_title': exp_map.get(pf.experiment_id) or 'Lab Experiment',
            'review_notes': pf.review_notes,
        }
        if include_counterpart_pii:
            flag_item['counterpart_name'] = other_user.name if other_user else 'Unknown'
            flag_item['counterpart_roll'] = other_user.roll_number if other_user else ''
        plag_flags.append(flag_item)

    # 3. Code Progression Anomaly Detection
    # Look for sudden leaps: e.g. 0/X passed on attempt 1, followed immediately by 100% pass on attempt 2 with zero incremental test-case progression
    ca_query = CodeAttempt.query.filter_by(student_id=student_id)
    if institution_id:
        ca_query = ca_query.join(User, CodeAttempt.student_id == User.id).filter(
            User.institution_id == institution_id
        )
    if session_id:
        ca_query = ca_query.filter_by(session_id=session_id)
    attempts = ca_query.order_by(CodeAttempt.submitted_at.asc()).all()

    anomalies = []
    prev_by_exp: dict[str, tuple[int, int]] = {}
    for a in attempts:
        passed = a.test_cases_passed or 0
        total = getattr(a, 'test_cases_total', None) or getattr(a, 'total_test_cases', 0) or 0
        prev = prev_by_exp.get(a.experiment_id)
        if prev is not None:
            prev_passed, prev_total = prev
            if prev_total > 0 and prev_passed == 0 and passed == total and total >= 5:
                # Sudden leap from 0 tests to 100% on a complex problem
                sub_dt = getattr(a, 'submitted_at', getattr(a, 'created_at', None))
                anomalies.append({
                    'type': 'instant_solution_leap',
                    'description': f'Abrupt jump from 0/{prev_total} to {passed}/{total} test cases passed',
                    'attempt_number': a.attempt_number,
                    'experiment_id': a.experiment_id,
                    'created_at': sub_dt.isoformat() if sub_dt else None,
                })
        prev_by_exp[a.experiment_id] = (passed, total)

    # 4. Integrity confidence.
    # Severity-weighted via the shared scorer so this endpoint and the
    # instructor integrity list can never disagree (they used to: one ignored
    # severity entirely, the other hardcoded four event types).
    from app.analytics.integrity_score import score_events
    scored = score_events([
        {'event_type': ev.event_type, 'severity': ev.severity} for ev in events
    ])
    active_plag_flags = [pf for pf in plag_flags if pf.get('status') != 'cleared']
    n_plag = len(active_plag_flags)
    deduction = scored['penalty'] + (15.0 * n_plag)

    # No proctor events, no submitted attempts and no flags is *absence of
    # evidence*, not proof of integrity: a student who never logged in used to
    # come back as a green "100% trustworthy".
    has_evidence = bool(events or attempts or plag_flags)
    confidence = max(0.0, round(100.0 - deduction, 1)) if has_evidence else None

    review_recommended = bool(
        confidence is not None and confidence < 70.0
        or severity_counts['high'] >= 1
        or len(active_plag_flags) > 0
        or len(anomalies) > 0
    )

    if confidence is None:
        band = 'no_data'
    elif confidence >= 85.0:
        band = 'trustworthy'
    elif confidence >= 70.0:
        band = 'minor_flags'
    elif confidence >= 50.0:
        band = 'suspicious'
    else:
        band = 'high_risk'

    return {
        'student_id': student_id,
        'student_name': user.name if user else 'Unknown',
        'integrity_confidence': confidence,
        'confidence_band': band,
        'review_recommended': review_recommended,
        'severity_breakdown': severity_counts,
        'violation_counts': dict(violation_counts),
        'timeline': timeline[:50],  # Latest 50 events
        'plagiarism_flags': plag_flags,
        'code_anomalies': anomalies,
    }


def get_integrity_review_queue(
    scope_level: str = 'institution',
    scope_id: Optional[str] = None,
    institution_id: Optional[str] = None,
    limit: int = 50,
) -> List[Dict[str, Any]]:
    """
    Ranks students with active proctoring flags, plagiarism flags, or integrity
    concerns within the academic scope.
    """
    entities = resolve_scope_entities(scope_level, scope_id, institution_id)
    student_ids = entities.get('student_ids', [])

    if not student_ids and institution_id and (scope_level or 'institution').lower() == 'institution' and not scope_id:
        users = User.query.filter_by(institution_id=institution_id, role='student', is_active=True).all()
        student_ids = [u.id for u in users]

    if not student_ids:
        return []

    # Filter to students who have ANY proctor events or plagiarism flags
    flagged_students = set()
    pe_sids_q = db.session.query(ProctorEvent.student_id).filter(
        ProctorEvent.student_id.in_(student_ids)
    )
    if institution_id:
        pe_sids_q = pe_sids_q.filter(ProctorEvent.institution_id == institution_id)
    pe_sids = pe_sids_q.distinct().all()
    for row in pe_sids:
        flagged_students.add(row[0])

    pf_rows_q = db.session.query(PlagiarismFlag.student_a_id, PlagiarismFlag.student_b_id).filter(
        (PlagiarismFlag.student_a_id.in_(student_ids))
        | (PlagiarismFlag.student_b_id.in_(student_ids))
    )
    if institution_id:
        pf_rows_q = pf_rows_q.filter(PlagiarismFlag.institution_id == institution_id)
    pf_rows = pf_rows_q.all()
    st_set = set(student_ids)
    for a_id, b_id in pf_rows:
        if a_id in st_set:
            flagged_students.add(a_id)
        if b_id in st_set:
            flagged_students.add(b_id)

    if not flagged_students:
        return []

    flagged_list = list(flagged_students)
    # Batch fetch all flagged users + plagiarism counterparts
    pe_query = ProctorEvent.query.filter(ProctorEvent.student_id.in_(flagged_list))
    if institution_id:
        pe_query = pe_query.filter_by(institution_id=institution_id)
    pe_by_student = defaultdict(list)
    for ev in pe_query.order_by(ProctorEvent.recorded_at.desc()).all():
        pe_by_student[ev.student_id].append(ev)

    plag_query = PlagiarismFlag.query.filter(
        or_(
            PlagiarismFlag.student_a_id.in_(flagged_list),
            PlagiarismFlag.student_b_id.in_(flagged_list),
        )
    )
    if institution_id:
        plag_query = plag_query.filter_by(institution_id=institution_id)
    plag_by_student = defaultdict(list)
    all_user_ids = set(flagged_list)
    for pf in plag_query.all():
        all_user_ids.add(pf.student_a_id)
        all_user_ids.add(pf.student_b_id)
        if pf.student_a_id in flagged_students:
            plag_by_student[pf.student_a_id].append(pf)
        if pf.student_b_id in flagged_students and pf.student_b_id != pf.student_a_id:
            plag_by_student[pf.student_b_id].append(pf)

    users_map = {
        u.id: u for u in User.query.filter(User.id.in_(list(all_user_ids))).all()
    } if all_user_ids else {}

    ca_by_student = defaultdict(list)
    ca_q = CodeAttempt.query.filter(CodeAttempt.student_id.in_(flagged_list))
    if institution_id:
        ca_q = ca_q.join(User, User.id == CodeAttempt.student_id).filter(
            User.institution_id == institution_id
        )
    for a in ca_q.order_by(CodeAttempt.submitted_at.asc()).all():
        ca_by_student[a.student_id].append(a)

    from app.analytics.integrity_score import score_events

    queue = []
    for sid in flagged_list:
        user = users_map.get(sid)
        events = pe_by_student.get(sid, [])
        plag_rows = plag_by_student.get(sid, [])
        attempts = ca_by_student.get(sid, [])

        violation_counts = defaultdict(int)
        severity_counts = {'high': 0, 'medium': 0, 'low': 0}
        timeline = []
        for ev in events:
            v_type = ev.event_type or 'unknown'
            sev = (ev.severity or 'low').lower()
            if sev not in severity_counts:
                sev = 'low'
            violation_counts[v_type] += 1
            severity_counts[sev] += 1
            timeline.append({
                'id': ev.id,
                'session_id': ev.session_id,
                'event_type': v_type,
                'severity': sev,
                'payload': ev.payload or {},
                'recorded_at': ev.recorded_at.isoformat() if ev.recorded_at else None,
            })

        plag_flags = []
        for pf in plag_rows:
            sim = float(pf.similarity_pct or 0.0)
            other_id = pf.student_b_id if pf.student_a_id == sid else pf.student_a_id
            other_user = users_map.get(other_id)
            plag_flags.append({
                'id': pf.id,
                'similarity_pct': sim,
                'status': pf.status,
                'counterpart_name': other_user.name if other_user else 'Unknown',
                'detected_at': pf.detected_at.isoformat() if pf.detected_at else None,
            })

        anomalies = []
        prev_by_exp: dict[str, tuple[int, int]] = {}
        for a in attempts:
            passed = a.test_cases_passed or 0
            total = getattr(a, 'test_cases_total', None) or getattr(a, 'total_test_cases', 0) or 0
            prev = prev_by_exp.get(a.experiment_id)
            if prev is not None:
                prev_passed, prev_total = prev
                if prev_total > 0 and prev_passed == 0 and passed == total and total >= 5:
                    sub_dt = getattr(a, 'submitted_at', getattr(a, 'created_at', None))
                    anomalies.append({
                        'type': 'instant_solution_leap',
                        'description': f'Abrupt jump from 0/{prev_total} to {passed}/{total} test cases passed',
                        'attempt_number': a.attempt_number,
                        'experiment_id': a.experiment_id,
                        'created_at': sub_dt.isoformat() if sub_dt else None,
                    })
            prev_by_exp[a.experiment_id] = (passed, total)

        scored = score_events([{'event_type': ev.event_type, 'severity': ev.severity} for ev in events])
        active_plag_flags = [pf for pf in plag_flags if pf.get('status') != 'cleared']
        deduction = scored['penalty'] + (15.0 * len(active_plag_flags))
        has_evidence = bool(events or attempts or plag_flags)
        confidence = max(0.0, round(100.0 - deduction, 1)) if has_evidence else None
        review_recommended = bool(
            (confidence is not None and confidence < 70.0)
            or severity_counts['high'] >= 1
            or len(active_plag_flags) > 0
            or len(anomalies) > 0
        )
        if confidence is None:
            band = 'no_data'
        elif confidence >= 85.0:
            band = 'trustworthy'
        elif confidence >= 70.0:
            band = 'minor_flags'
        elif confidence >= 50.0:
            band = 'suspicious'
        else:
            band = 'high_risk'

        report = {
            'student_id': sid,
            'student_name': user.name if user else 'Unknown',
            'integrity_confidence': confidence,
            'confidence_band': band,
            'review_recommended': review_recommended,
            'severity_breakdown': severity_counts,
            'violation_counts': dict(violation_counts),
            'timeline': timeline[:50],
            'plagiarism_flags': plag_flags,
            'code_anomalies': anomalies,
        }
        if report['review_recommended'] or (confidence is not None and confidence < 85.0):
            queue.append(report)

    # Sort ascending by confidence (lowest confidence / most suspicious first)
    queue.sort(key=lambda x: (x['integrity_confidence'] is None, x['integrity_confidence'] or 0))

    return queue[:limit]
