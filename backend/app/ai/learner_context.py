"""
app/ai/learner_context.py — the Context Engine: live learner profiles that
make the tutor "know them properly".

build_role_context(user) assembles a compact markdown block injected into
LAYER 3 of every harness prompt:

  student / platform_user : level, XP, streak, accuracy, strongest/weakest
                            topics (from the verified analytics engines),
                            recent mistakes with problem titles, current
                            courses, and the user's durable goal
  instructor              : experiments, this-week sessions, students, flags
  admin                   : platform totals (users, institutions, DAU)

Snapshots cache into ai_learner_memory (10-minute TTL) so per-message cost
stays trivial; the durable goal/notes always merge in fresh.
"""
from datetime import datetime, timedelta

from app.extensions import db
from app.models.ai_memory import AILearnerMemory

SNAPSHOT_TTL_MINUTES = 10


def _get_memory(user_id):
    mem = AILearnerMemory.query.filter_by(user_id=user_id).first()
    if not mem:
        mem = AILearnerMemory(user_id=user_id)
        db.session.add(mem)
        db.session.flush()
    return mem


def _classify_error_label(status: str = '', stderr: str = '', compile_output: str = '') -> str:
    """Normalize a submission status or stderr/compile output into a canonical error category."""
    s = (status or '').strip().lower()
    blob = f"{stderr or ''} {compile_output or ''}".lower()
    if s in ('syntax error', 'syntax_error') or 'syntaxerror' in blob or 'indentationerror' in blob:
        return 'SyntaxError'
    if s in ('ce', 'compile_error', 'compilation error') or 'compile' in s or 'error:' in blob and (
        'expected' in blob or 'undeclared' in blob or 'cannot find symbol' in blob
    ):
        return 'CompilationError'
    if s in ('tle', 'timeout', 'time limit exceeded') or 'time limit' in blob or 'timed out' in blob:
        return 'TimeLimitExceeded'
    if s in ('re', 'runtime_error', 'runtime error') or any(
        tok in blob for tok in (
            'traceback', 'exception', 'indexerror', 'keyerror', 'typeerror', 'valueerror',
            'zerodivisionerror', 'attributeerror', 'nameerror', 'nullpointer', 'segfault',
            'segmentation fault', 'outofbounds', 'stack overflow', 'recursionerror',
        )
    ):
        return 'RuntimeError'
    if s in ('wronganswer', 'wrong answer', 'wrong_answer', 'wa', 'fail', 'failed'):
        return 'WrongAnswer'
    if s in ('accepted', 'ac', 'success', 'passed'):
        return 'Accepted'
    if blob.strip():
        return 'RuntimeError'
    return 'WrongAnswer'


def _learner_snapshot(user) -> str:
    from app.models.practice import StudentXP, PracticeSubmission, Problem
    from app.platform_user_analytics.activity import (
        get_practice_topic_mastery, get_platform_user_accuracy_and_bests,
    )

    xp = StudentXP.query.filter_by(student_id=user.id).first()
    acc = get_platform_user_accuracy_and_bests(user.id)
    dm = acc.get('difficulty_mix') or {}
    topics = get_practice_topic_mastery(user.id) or []

    def _topic_attempts(t: dict) -> int:
        for k in ('attempts', 'total_attempts', 'attempted', 'submissions'):
            v = t.get(k)
            if v is not None:
                return int(v or 0)
        return int(t.get('total_solved') or 0)

    attempted_topics = [t for t in topics if _topic_attempts(t) > 0 or (t.get('total_solved') or 0) > 0]
    unexplored_topics = [t for t in topics if _topic_attempts(t) == 0 and (t.get('total_solved') or 0) == 0]

    strongest = sorted(
        [t for t in attempted_topics if (t.get('strength') or 0) >= 65],
        key=lambda t: -(t.get('strength') or 0),
    )[:3]
    weak_topics = sorted(
        [t for t in attempted_topics if (t.get('strength') or 0) < 65],
        key=lambda t: (t.get('strength') or 0),
    )[:3]

    # recent mistakes + behavior metrics (last 60 non-run practice submissions)
    wrongs = (PracticeSubmission.query
              .filter_by(student_id=user.id, is_run=False)
              .order_by(PracticeSubmission.submitted_at.desc()).limit(60).all())
    wrong_problem_ids = list({
        s.problem_id for s in wrongs
        if s.status not in ('Accepted',) and s.problem_id
    })
    problems_by_id = (
        {p.id: p for p in Problem.query.filter(Problem.id.in_(wrong_problem_ids)).all()}
        if wrong_problem_ids else {}
    )
    mistakes, seen = [], set()
    error_counts: dict[str, int] = {}
    attempts_by_problem: dict[str, int] = {}
    solved_problem_ids: set[str] = set()
    now_dt = datetime.utcnow()
    recent_7d = 0
    prior_7d = 0
    for s in wrongs:
        if s.problem_id:
            attempts_by_problem[s.problem_id] = attempts_by_problem.get(s.problem_id, 0) + 1
            if s.status == 'Accepted':
                solved_problem_ids.add(s.problem_id)
        if s.submitted_at:
            age_days = (now_dt - s.submitted_at).total_seconds() / 86400.0
            if age_days <= 7:
                recent_7d += 1
            elif age_days <= 14:
                prior_7d += 1
        if s.status not in ('Accepted',):
            cat = _classify_error_label(
                s.status,
                getattr(s, 'stderr', '') or '',
                getattr(s, 'compile_output', '') or '',
            )
            error_counts[cat] = error_counts.get(cat, 0) + 1
        if s.status in ('Accepted',) or s.problem_id in seen:
            continue
        seen.add(s.problem_id)
        p = problems_by_id.get(s.problem_id)
        if p and len(mistakes) < 3:
            mistakes.append(f"{p.title} ({p.difficulty}, {p.nexlab_topic})")

    lines = [f"LEARNER PROFILE — {user.full_name}:"]
    if xp:
        lines.append(f"- Level {xp.level} ({xp.level_name}), {xp.total_xp or 0} XP, "
                     f"{xp.streak_days or 0}-day streak, {xp.problems_solved or 0} problems solved")
    if dm:
        lines.append(f"- Accuracy: acceptance {dm.get('acceptance_rate', 0)}%, "
                     f"first-try {dm.get('first_try_rate', 0)}% · "
                     f"solved mix easy {dm.get('easy', 0)} / medium {dm.get('medium', 0)} / hard {dm.get('hard', 0)}")
    if strongest:
        lines.append("- Strongest topics: " + ", ".join(
            f"{t['topic']} ({t['strength']:.0f})" for t in strongest))
    if weak_topics:
        lines.append("- Weak topics (attempted, needs practice): " + ", ".join(
            f"{t['topic']} ({t['strength']:.0f})" for t in weak_topics))
    if unexplored_topics:
        lines.append("- Unexplored topics (0 attempts): " + ", ".join(
            str(t['topic']) for t in unexplored_topics[:4]))
    if mistakes:
        lines.append("- Recent mistakes to revisit: " + "; ".join(mistakes))

    # Enrich with institutional lab context (SPARK, recent CodeAttempts, Grades, section-scoped LabSession)
    try:
        from app.models.submission import CodeAttempt
        from app.models.experiment import Experiment
        from app.models.grading import Grade
        from app.models.session import LabSession
        from app.models.academic import SectionStudent, SectionSubject
        from app.models.knowledge import StudentRanking, ConceptMastery

        ranking = (
            StudentRanking.query.filter_by(student_id=user.id)
            .order_by(StudentRanking.updated_at.desc())
            .first()
        )
        if ranking:
            lines.append(
                f"- SPARK profile: overall {round(float(ranking.rank_score or 0), 1)}, "
                f"mastery {round(float(ranking.mastery_score or 0), 1)}, "
                f"engagement {round(float(ranking.engagement_score or 0), 1)}, "
                f"effort {round(float(ranking.effort_score or 0), 1)}, "
                f"efficiency {round(float(ranking.efficiency_score or 0), 1)}, "
                f"consistency {round(float(ranking.consistency_score or 0), 1)}"
                + (f" (rank #{ranking.rank_position})" if ranking.rank_position else "")
            )

        masteries = (
            ConceptMastery.query.filter_by(student_id=user.id)
            .order_by(ConceptMastery.mastery_score.asc())
            .all()
        )
        if masteries:
            weak_m = [m for m in masteries if (getattr(m, 'experiment_count', 0) or 0) > 0 and float(m.mastery_score or 0) < 65.0][:3]
            strong_m = [m for m in reversed(masteries) if (getattr(m, 'experiment_count', 0) or 0) > 0 and float(m.mastery_score or 0) >= 65.0][:3]
            if weak_m:
                lines.append("- Lab weak concepts (<65%): " + ", ".join(
                    f"{m.concept} ({round(float(m.mastery_score or 0), 1)}%)" for m in weak_m))
            if strong_m:
                lines.append("- Lab strong concepts (>=65%): " + ", ".join(
                    f"{m.concept} ({round(float(m.mastery_score or 0), 1)}%)" for m in strong_m))

        recent_atts = (
            CodeAttempt.query.filter_by(student_id=user.id)
            .order_by(CodeAttempt.submitted_at.desc())
            .limit(20)
            .all()
        )
        if recent_atts:
            recent_att = recent_atts[0]
            exp = db.session.get(Experiment, recent_att.experiment_id)
            exp_name = exp.title if exp else recent_att.experiment_id
            err_snip = ((recent_att.stderr or recent_att.compile_output or '').strip().splitlines() or [''])[-1][:140]
            lines.append(
                f"- Latest lab attempt: {exp_name} ({recent_att.language}, "
                f"{recent_att.test_cases_passed or 0}/{recent_att.test_cases_total or 0} tests passed"
                + (f", last error: {err_snip}" if err_snip else "") + ")"
            )
            for a in recent_atts:
                if (a.compile_status or '').lower() not in ('success', 'accepted', ''):
                    cat = _classify_error_label(a.compile_status, a.stderr, a.compile_output)
                    error_counts[cat] = error_counts.get(cat, 0) + 1
                elif (a.test_cases_total or 0) > 0 and (a.test_cases_passed or 0) < (a.test_cases_total or 0):
                    error_counts['WrongAnswer'] = error_counts.get('WrongAnswer', 0) + 1
                if a.submitted_at:
                    age_days = (now_dt - a.submitted_at).total_seconds() / 86400.0
                    if age_days <= 7:
                        recent_7d += 1
                    elif age_days <= 14:
                        prior_7d += 1

        recent_grades = (
            Grade.query.filter(Grade.student_id == user.id, Grade.final_grade.isnot(None))
            .order_by(Grade.graded_at.desc())
            .limit(3)
            .all()
        )
        if recent_grades:
            avg_g = round(sum(float(g_row.final_grade or 0) for g_row in recent_grades) / len(recent_grades), 1)
            lines.append(f"- Recent lab grades average: {avg_g}% across last {len(recent_grades)} graded lab(s)")

        # Scope active LabSession strictly to the student's enrolled section(s)
        sec_ids = [r.section_id for r in SectionStudent.query.filter_by(student_id=user.id).all()]
        ss_ids = (
            [ss.id for ss in SectionSubject.query.filter(SectionSubject.section_id.in_(sec_ids)).all()]
            if sec_ids else []
        )
        if ss_ids:
            active_sess = (
                LabSession.query.filter(
                    LabSession.section_subject_id.in_(ss_ids),
                    LabSession.status == 'active',
                )
                .order_by(LabSession.started_at.desc())
                .first()
            )
            if active_sess:
                lines.append(f"- Active lab session (your section): {active_sess.title} (mode={active_sess.current_mode or 'coding'})")
    except Exception:
        pass

    # Concise behavior_snapshot summarizing habits, dominant error, and momentum
    behavior_parts = []
    if solved_problem_ids:
        avg_att = round(sum(attempts_by_problem.get(pid, 1) for pid in solved_problem_ids) / len(solved_problem_ids), 2)
        behavior_parts.append(f"avg {avg_att} attempts/solved")
    if error_counts:
        dom_err, dom_cnt = max(error_counts.items(), key=lambda kv: kv[1])
        behavior_parts.append(f"dominant error: {dom_err} ({dom_cnt})")
    if recent_7d or prior_7d:
        if recent_7d > prior_7d:
            trend = f"accelerating ({recent_7d} vs {prior_7d} prior 7d)"
        elif recent_7d < prior_7d:
            trend = f"cooling ({recent_7d} vs {prior_7d} prior 7d)"
        else:
            trend = f"steady ({recent_7d} last 7d)"
        behavior_parts.append(f"velocity: {trend}")
    if behavior_parts:
        lines.append("- Behavior snapshot: " + " · ".join(behavior_parts))

    return "\n".join(lines)


def _instructor_snapshot(user) -> str:
    from app.models.experiment import Experiment
    from app.models.session import LabSession
    from app.models.feedback import PlagiarismFlag
    from datetime import timezone

    iid = user.institution_id
    if not iid:
        return f"TEACHING CONTEXT — {user.full_name}:\n- No institution assigned"
    exps = Experiment.query.filter_by(institution_id=iid, instructor_id=user.id).count()
    week_ago = datetime.utcnow() - timedelta(days=7)
    sessions_w = LabSession.query.filter(
        LabSession.institution_id == iid,
        LabSession.scheduled_at >= week_ago).count()
    from app.models.user import User
    students = User.query.filter_by(institution_id=iid, role='student').count()
    flags = PlagiarismFlag.query.filter(
        PlagiarismFlag.institution_id == iid,
        PlagiarismFlag.detected_at >= week_ago).count() if hasattr(PlagiarismFlag, 'detected_at') else 0
    return (f"TEACHING CONTEXT — {user.full_name}:\n"
            f"- {exps} experiments authored · {sessions_w} sessions scheduled in the last 7 days\n"
            f"- {students} students in the institution · {flags} plagiarism flags this week")


def _institution_admin_snapshot(user) -> str:
    from sqlalchemy import func
    from app.models.user import User
    from app.models.session import LabSession
    from app.models.feedback import PlagiarismFlag
    from app.models.ai_usage import AIUsageLog

    iid = user.institution_id
    if not iid:
        return f"INSTITUTION CONTEXT — {user.full_name} (Institution Admin):\n- No institution assigned"

    week_ago = datetime.utcnow() - timedelta(days=7)
    total_users = User.query.filter_by(institution_id=iid).count()
    students = User.query.filter_by(institution_id=iid, role='student').count()
    instructors = User.query.filter_by(institution_id=iid, role='instructor').count()
    active_sessions = LabSession.query.filter(
        LabSession.institution_id == iid,
        LabSession.status == 'active',
    ).count()
    recent_flags = PlagiarismFlag.query.filter(
        PlagiarismFlag.institution_id == iid,
        PlagiarismFlag.detected_at >= week_ago,
    ).count() if hasattr(PlagiarismFlag, 'detected_at') else 0
    ai_tokens_7d = (
        db.session.query(func.coalesce(func.sum(AIUsageLog.total_tokens), 0))
        .filter(
            AIUsageLog.institution_id == iid,
            AIUsageLog.created_at >= week_ago,
        )
        .scalar()
    )
    return (
        f"INSTITUTION CONTEXT — {user.full_name} (Institution Admin):\n"
        f"- {total_users} users ({students} students, {instructors} instructors)\n"
        f"- {active_sessions} active sessions · {recent_flags} plagiarism flags in the last 7 days\n"
        f"- {int(ai_tokens_7d or 0):,} AI tokens used in the last 7 days"
    )


def _admin_snapshot(user) -> str:
    from app.models.user import User
    from app.models.institution import Institution
    from sqlalchemy import text
    total = User.query.count()
    insts = Institution.query.count()
    # platform_metrics_daily is created by migrate_admin_p3.py; if it is
    # missing, degrade gracefully instead of aborting the request transaction
    # (a failing raw query poisons every later commit in this request).
    dau = None
    try:
        dau = db.session.execute(text("""
            SELECT value FROM platform_metrics_daily
            WHERE metric='dau' AND institution_id='platform'
            ORDER BY day DESC LIMIT 1
        """)).scalar()
    except Exception as exc:
        import logging
        logging.getLogger(__name__).warning('learner_context admin snapshot DAU fallback: %s', exc)
        db.session.rollback()
    return (f"PLATFORM CONTEXT — {user.full_name} (Platform Admin):\n"
            f"- {total} users across {insts} institutions"
            + (f" · latest snapshot DAU {int(float(dau))}" if dau is not None else ""))


def build_role_context(user) -> str:
    """Compact, cached, role-aware context block for the harness prompt."""
    role = (user.role or 'student').lower()
    try:
        if role in ('student', 'platform_user'):
            mem = _get_memory(user.id)
            fresh = mem.snapshot_at and (
                datetime.utcnow() - mem.snapshot_at) < timedelta(minutes=SNAPSHOT_TTL_MINUTES)
            if not fresh or not mem.snapshot:
                mem.snapshot = _learner_snapshot(user)
                mem.snapshot_at = datetime.utcnow()
                db.session.commit()
            block = mem.snapshot or ''
            durable = []
            if mem.goal:
                durable.append(f"- Stated goal: {mem.goal.strip()[:500]}")
            if mem.preferred_language:
                durable.append(f"- Preferred language: {mem.preferred_language.strip()[:30]}")
            if mem.tutor_notes:
                notes_text = mem.tutor_notes.strip()[:2000]
                durable.append(f"- Tutor notes (memory): {notes_text}")
            if durable:
                block += "\n" + "\n".join(durable)
            return block
        if role == 'instructor':
            return _instructor_snapshot(user)
        if role == 'institution_admin':
            return _institution_admin_snapshot(user)
        if role in ('admin', 'platform_admin'):
            return _admin_snapshot(user)
    except Exception as exc:
        import logging
        logging.getLogger(__name__).warning('learner_context build failed: %s', exc)
        # The context engine must NEVER break a tutor turn — degrade silently.
        # CRITICAL: roll back any aborted transaction. If a raw SQL statement
        # above failed, the Postgres transaction is aborted; without a rollback
        # every later commit in this request would silently discard the
        # caller's uncommitted work (e.g. the chat session row) and end with
        # a foreign-key violation.
        try:
            db.session.rollback()
        except Exception:
            pass
        return ''
    return ''


def save_learning_goal(user_id, goal=None, preferred_language=None, note=None):
    """Durable tutor memory writes (used by the tutor tool + profile API)."""
    mem = _get_memory(user_id)
    if goal is not None:
        mem.goal = goal.strip()[:500] or None
    if preferred_language is not None:
        mem.preferred_language = preferred_language.strip()[:30] or None
    if note is not None:
        existing = (mem.tutor_notes or '').strip()
        mem.tutor_notes = (note.strip()[:500] + ('\n' + existing if existing else ''))[:2000]
    db.session.commit()
    return mem
