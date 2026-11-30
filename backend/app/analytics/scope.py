"""
Scope Hierarchy Resolver:
Resolves the set of student_ids, experiment_ids, section_subject_ids, and session_ids
across any academic slicing dimension:
  'experiment'  -> Single experiment
  'subject'     -> Subject within curriculum
  'section'     -> Class section
  'year'        -> Academic year / batch
  'department'  -> Academic department
  'institution' -> Entire institution
  'platform'    -> Cross-institution platform
"""
from typing import Dict, List, Optional, Set
from app.extensions import db
from app.models.user import User
from app.models.academic import AcademicYear, Batch, Department, Section, SectionStudent, SectionSubject
from app.models.subject import Subject
from app.models.experiment import Experiment
from app.models.session import LabSession


def resolve_scope_entities(
    scope_level: str,
    scope_id: Optional[str] = None,
    institution_id: Optional[str] = None,
) -> Dict[str, List[str]]:
    """
    Returns a dictionary of resolved ID lists:
    {
        'student_ids': [...],
        'experiment_ids': [...],
        'section_ids': [...],
        'section_subject_ids': [...],
        'session_ids': [...]
    }
    """
    scope_level = (scope_level or 'institution').lower()

    student_ids: Set[str] = set()
    experiment_ids: Set[str] = set()
    section_ids: Set[str] = set()
    ss_ids: Set[str] = set()
    session_ids: Set[str] = set()

    if scope_level != 'platform' and not institution_id:
        return {
            'student_ids': [],
            'experiment_ids': [],
            'section_ids': [],
            'section_subject_ids': [],
            'session_ids': [],
        }

    if scope_level == 'student' and scope_id:
        # A student's analytics scope is their own enrolled sections and the
        # section-subject assignments attached to those sections — never every
        # course/experiment in the institution.
        enrolled = SectionStudent.query.filter_by(student_id=scope_id).all()
        section_ids = {row.section_id for row in enrolled}
        if section_ids:
            section_q = Section.query.filter(Section.id.in_(section_ids))
            if institution_id:
                section_q = section_q.filter(Section.institution_id == institution_id)
            section_ids = {row.id for row in section_q.all()}
        if section_ids:
            ss_q = SectionSubject.query.filter(SectionSubject.section_id.in_(section_ids))
            if institution_id:
                ss_q = ss_q.filter(SectionSubject.institution_id == institution_id)
            ss_rows = ss_q.all()
            ss_ids.update(row.id for row in ss_rows)
            subject_ids = {row.subject_id for row in ss_rows}
            exp_q = Experiment.query.filter(Experiment.subject_id.in_(subject_ids), Experiment.is_published.is_(True)) if subject_ids else Experiment.query.filter(db.literal(False))
            if institution_id:
                exp_q = exp_q.filter(Experiment.institution_id == institution_id)
            experiment_ids.update(row.id for row in exp_q.all())
            if ss_ids:
                sess_q = LabSession.query.filter(LabSession.section_subject_id.in_(ss_ids))
                if institution_id:
                    sess_q = sess_q.filter(LabSession.institution_id == institution_id)
                session_ids.update(row.id for row in sess_q.all())

    elif scope_level == 'experiment' and scope_id:
        exp_q = Experiment.query.filter_by(id=scope_id)
        if institution_id:
            exp_q = exp_q.filter_by(institution_id=institution_id)
        exp = exp_q.first()
        if exp:
            experiment_ids.add(exp.id)
            if exp.subject_id:
                ss_q = SectionSubject.query.filter_by(subject_id=exp.subject_id)
                if institution_id:
                    ss_q = ss_q.filter_by(institution_id=institution_id)
                for s in ss_q.all():
                    ss_ids.add(s.id)
                    section_ids.add(s.section_id)
                if section_ids:
                    stud_rows = SectionStudent.query.filter(SectionStudent.section_id.in_(list(section_ids))).all()
                    for sr in stud_rows:
                        student_ids.add(sr.student_id)
                sess_q = LabSession.query.filter(LabSession.experiment_id == exp.id)
                if institution_id:
                    sess_q = sess_q.filter(LabSession.institution_id == institution_id)
                for sr in sess_q.all():
                    session_ids.add(sr.id)

    elif scope_level == 'subject' and scope_id:
        actual_subj_id = scope_id
        ss_match_q = SectionSubject.query.filter_by(id=scope_id)
        if institution_id:
            ss_match_q = ss_match_q.filter_by(institution_id=institution_id)
        ss_match = ss_match_q.first()
        if ss_match:
            actual_subj_id = ss_match.subject_id
            ss_ids.add(ss_match.id)
            section_ids.add(ss_match.section_id)
        elif institution_id:
            subj = Subject.query.filter_by(id=actual_subj_id, institution_id=institution_id).first()
            if not subj:
                actual_subj_id = None

        if actual_subj_id:
            exp_q = Experiment.query.filter_by(subject_id=actual_subj_id)
            if institution_id:
                exp_q = exp_q.filter_by(institution_id=institution_id)
            for e in exp_q.all():
                experiment_ids.add(e.id)
            ss_q = SectionSubject.query.filter_by(subject_id=actual_subj_id)
            if institution_id:
                ss_q = ss_q.filter_by(institution_id=institution_id)
            for s in ss_q.all():
                ss_ids.add(s.id)
                section_ids.add(s.section_id)
            if section_ids:
                stud_rows = SectionStudent.query.filter(SectionStudent.section_id.in_(list(section_ids))).all()
                for sr in stud_rows:
                    student_ids.add(sr.student_id)
            if ss_ids:
                sess_q = LabSession.query.filter(LabSession.section_subject_id.in_(list(ss_ids)))
                if institution_id:
                    sess_q = sess_q.filter(LabSession.institution_id == institution_id)
                for sr in sess_q.all():
                    session_ids.add(sr.id)

    elif scope_level in ('section', 'section_subject') and scope_id:
        actual_section_id = scope_id
        ss_match_q = SectionSubject.query.filter_by(id=scope_id)
        if institution_id:
            ss_match_q = ss_match_q.filter_by(institution_id=institution_id)
        ss_match = ss_match_q.first()
        if ss_match:
            actual_section_id = ss_match.section_id
            ss_ids.add(ss_match.id)
            sub_exp_q = Experiment.query.filter_by(subject_id=ss_match.subject_id)
            if institution_id:
                sub_exp_q = sub_exp_q.filter_by(institution_id=institution_id)
            for e in sub_exp_q.all():
                experiment_ids.add(e.id)

        sec_q = Section.query.filter_by(id=actual_section_id)
        if institution_id:
            sec_q = sec_q.filter_by(institution_id=institution_id)
        if sec_q.first():
            section_ids.add(actual_section_id)
            stud_rows = SectionStudent.query.filter_by(section_id=actual_section_id).all()
            for sr in stud_rows:
                student_ids.add(sr.student_id)
            ss_q = SectionSubject.query.filter_by(section_id=actual_section_id)
            if institution_id:
                ss_q = ss_q.filter_by(institution_id=institution_id)
            for s in ss_q.all():
                ss_ids.add(s.id)
                sub_exp_q = Experiment.query.filter_by(subject_id=s.subject_id)
                if institution_id:
                    sub_exp_q = sub_exp_q.filter_by(institution_id=institution_id)
                for e in sub_exp_q.all():
                    experiment_ids.add(e.id)
            if ss_ids:
                sess_q = LabSession.query.filter(LabSession.section_subject_id.in_(list(ss_ids)))
                if institution_id:
                    sess_q = sess_q.filter(LabSession.institution_id == institution_id)
                for sr in sess_q.all():
                    session_ids.add(sr.id)

    elif scope_level in ('year', 'batch') and scope_id:
        batch_q = Batch.query.filter((Batch.id == scope_id) | (Batch.year_id == scope_id))
        if institution_id:
            batch_q = batch_q.filter(Batch.institution_id == institution_id)
        batches = batch_q.all()
        b_ids = [b.id for b in batches]
        if b_ids:
            sec_q = Section.query.filter(Section.batch_id.in_(b_ids))
            if institution_id:
                sec_q = sec_q.filter(Section.institution_id == institution_id)
            for s in sec_q.all():
                section_ids.add(s.id)
        if section_ids:
            stud_rows = SectionStudent.query.filter(SectionStudent.section_id.in_(list(section_ids))).all()
            for sr in stud_rows:
                student_ids.add(sr.student_id)
            ss_q = SectionSubject.query.filter(SectionSubject.section_id.in_(list(section_ids)))
            if institution_id:
                ss_q = ss_q.filter(SectionSubject.institution_id == institution_id)
            yr_subj_ids = set()
            for s in ss_q.all():
                ss_ids.add(s.id)
                if s.subject_id:
                    yr_subj_ids.add(s.subject_id)
            if yr_subj_ids:
                yr_exp_q = Experiment.query.filter(Experiment.subject_id.in_(list(yr_subj_ids)))
                if institution_id:
                    yr_exp_q = yr_exp_q.filter(Experiment.institution_id == institution_id)
                for e in yr_exp_q.all():
                    experiment_ids.add(e.id)
            if ss_ids:
                sess_q = LabSession.query.filter(LabSession.section_subject_id.in_(list(ss_ids)))
                if institution_id:
                    sess_q = sess_q.filter(LabSession.institution_id == institution_id)
                for sr in sess_q.all():
                    session_ids.add(sr.id)

    elif scope_level == 'department' and scope_id:
        user_q = User.query.filter_by(department_id=scope_id, role='student', is_active=True)
        if institution_id:
            user_q = user_q.filter_by(institution_id=institution_id)
        for u in user_q.all():
            student_ids.add(u.id)
        sub_q = Subject.query.filter_by(department_id=scope_id)
        if institution_id:
            sub_q = sub_q.filter_by(institution_id=institution_id)
        sub_ids = [sub.id for sub in sub_q.all()]
        if sub_ids:
            exp_q = Experiment.query.filter(Experiment.subject_id.in_(sub_ids))
            if institution_id:
                exp_q = exp_q.filter(Experiment.institution_id == institution_id)
            for e in exp_q.all():
                experiment_ids.add(e.id)
            ss_q = SectionSubject.query.filter(SectionSubject.subject_id.in_(sub_ids))
            if institution_id:
                ss_q = ss_q.filter(SectionSubject.institution_id == institution_id)
            for s in ss_q.all():
                ss_ids.add(s.id)
                section_ids.add(s.section_id)
            if ss_ids:
                sess_q = LabSession.query.filter(LabSession.section_subject_id.in_(list(ss_ids)))
                if institution_id:
                    sess_q = sess_q.filter(LabSession.institution_id == institution_id)
                for sr in sess_q.all():
                    session_ids.add(sr.id)

    elif scope_level == 'institution':
        iid = institution_id
        if iid:
            users = User.query.filter_by(institution_id=iid, role='student', is_active=True).all()
            for u in users:
                student_ids.add(u.id)
            exps = Experiment.query.filter_by(institution_id=iid).all()
            for e in exps:
                experiment_ids.add(e.id)
            secs = Section.query.filter_by(institution_id=iid).all()
            for s in secs:
                section_ids.add(s.id)
            sss = SectionSubject.query.filter_by(institution_id=iid).all()
            for s in sss:
                ss_ids.add(s.id)
            sess_rows = LabSession.query.filter_by(institution_id=iid).all()
            for sr in sess_rows:
                session_ids.add(sr.id)

    elif scope_level == 'platform':
        users = User.query.filter_by(role='student', is_active=True).all()
        for u in users:
            student_ids.add(u.id)

    return {
        'student_ids': list(student_ids),
        'experiment_ids': list(experiment_ids),
        'section_ids': list(section_ids),
        'section_subject_ids': list(ss_ids),
        'session_ids': list(session_ids),
    }


# ── Grade scope rule ─────────────────────────────────────────────────────────
def grade_scope_filter(query, experiment_ids: Optional[List[str]] = None,
                       include_unattributed: bool = False):
    """
    The single definition of "which grades count".

    A grade is attributable only when it points at an experiment. Every
    analytics surface (instructor, student, institution) applies this rule, so a
    student's average is the same number on every screen.

    Grades with ``experiment_id IS NULL`` are counted as *unattributed* and
    reported separately (``count_unattributed_grades``) instead of silently
    bending an average.
    """
    from app.models.experiment import Experiment
    from app.models.grading import Grade

    if include_unattributed:
        return query

    query = query.filter(Grade.experiment_id.isnot(None))
    if experiment_ids is not None:
        if not experiment_ids:
            # An empty scope means "nothing matches", not "everything".
            return query.filter(db.literal(False))
        query = query.filter(Grade.experiment_id.in_(experiment_ids))
    return query


def count_unattributed_grades(
    student_ids: Optional[List[str]] = None,
    institution_id: Optional[str] = None,
) -> int:
    """How many grade rows exist that cannot be attributed to an experiment."""
    from app.models.grading import Grade
    if not student_ids:
        return 0
    q = Grade.query.filter(
        Grade.student_id.in_(student_ids),
        Grade.experiment_id.is_(None),
        Grade.final_grade.isnot(None),
    )
    if institution_id:
        q = q.join(User, Grade.student_id == User.id).filter(User.institution_id == institution_id)
    return q.count()


def resolve_institution_filters(
    institution_id: str,
    academic_year_id: Optional[str] = None,
    department_id: Optional[str] = None,
    batch_id: Optional[str] = None,
    section_id: Optional[str] = None,
    subject_id: Optional[str] = None,
) -> Dict[str, object]:
    """
    Canonical intersecting filter resolver for all Institution Analytics endpoints.
    Intersects academic_year_id, department_id, batch_id, section_id, and subject_id.
    When any filter is active and matches nothing, returns empty lists (never falls back to all).
    """
    ay_id = academic_year_id if academic_year_id and academic_year_id != 'all' else None
    dept_id = department_id if department_id and department_id != 'all' else None
    b_id = batch_id if batch_id and batch_id != 'all' else None
    sec_id = section_id if section_id and section_id != 'all' else None
    subj_id = subject_id if subject_id and subject_id != 'all' else None

    is_filtered = any([ay_id, dept_id, b_id, sec_id, subj_id])
    is_archived_year = False
    if ay_id:
        ay = AcademicYear.query.filter_by(id=ay_id, institution_id=institution_id).first()
        if ay and not bool(ay.is_active):
            is_archived_year = True

    # Base students in institution (include deactivated/graduated students for archived years)
    stu_query = User.query.filter_by(institution_id=institution_id, role='student')
    if not is_archived_year:
        stu_query = stu_query.filter_by(is_active=True)
    all_stu_rows = stu_query.all()
    stu_ids: Set[str] = {u.id for u in all_stu_rows}

    # Base sections in institution
    all_sec_rows = Section.query.filter_by(institution_id=institution_id).all()
    sec_ids: Set[str] = {s.id for s in all_sec_rows}

    # Base batches in institution
    all_batches = Batch.query.filter_by(institution_id=institution_id).all()
    batch_map = {b.id: b for b in all_batches}

    if ay_id:
        ay_batch_ids = {b.id for b in all_batches if b.year_id == ay_id}
        ay_sec_ids = {s.id for s in all_sec_rows if s.batch_id in ay_batch_ids}
        sec_ids &= ay_sec_ids
        if ay_sec_ids:
            ay_stu_ids = {
                ss.student_id for ss in SectionStudent.query.filter(
                    SectionStudent.section_id.in_(list(ay_sec_ids))
                ).all()
            }
        else:
            ay_stu_ids = set()
        stu_ids &= ay_stu_ids

    if dept_id:
        dept_stu_ids = {u.id for u in all_stu_rows if u.department_id == dept_id}
        dept_batch_ids = {b.id for b in all_batches if b.department_id == dept_id}
        dept_sec_ids = {s.id for s in all_sec_rows if s.batch_id in dept_batch_ids}
        # Also include sections teaching subjects in this department
        dept_subj_ids = {
            sb.id for sb in Subject.query.filter_by(institution_id=institution_id, department_id=dept_id).all()
        }
        if dept_subj_ids:
            for ss_row in SectionSubject.query.filter(
                SectionSubject.institution_id == institution_id,
                SectionSubject.subject_id.in_(list(dept_subj_ids)),
            ).all():
                dept_sec_ids.add(ss_row.section_id)
        sec_ids &= dept_sec_ids
        stu_ids &= dept_stu_ids

    if b_id:
        b_sec_ids = {s.id for s in all_sec_rows if s.batch_id == b_id}
        sec_ids &= b_sec_ids
        if b_sec_ids:
            b_stu_ids = {
                ss.student_id for ss in SectionStudent.query.filter(
                    SectionStudent.section_id.in_(list(b_sec_ids))
                ).all()
            }
        else:
            b_stu_ids = set()
        stu_ids &= b_stu_ids

    if sec_id:
        sec_ids &= {sec_id}
        s_stu_ids = {
            ss.student_id for ss in SectionStudent.query.filter_by(section_id=sec_id).all()
        }
        stu_ids &= s_stu_ids

    # Resolve SectionSubjects for the matched sections
    if sec_ids:
        ss_q = SectionSubject.query.filter(
            SectionSubject.institution_id == institution_id,
            SectionSubject.section_id.in_(list(sec_ids)),
        )
        if subj_id:
            ss_q = ss_q.filter(SectionSubject.subject_id == subj_id)
        ss_rows = ss_q.all()
    else:
        ss_rows = []

    if subj_id:
        subj_sec_ids = {r.section_id for r in ss_rows}
        sec_ids &= subj_sec_ids
        if subj_sec_ids:
            subj_stu_ids = {
                ss.student_id for ss in SectionStudent.query.filter(
                    SectionStudent.section_id.in_(list(subj_sec_ids))
                ).all()
            }
        else:
            subj_stu_ids = set()
        stu_ids &= subj_stu_ids

    ss_ids = [r.id for r in ss_rows]
    instructor_ids = list({r.instructor_id for r in ss_rows if r.instructor_id})
    matched_subj_ids = list({r.subject_id for r in ss_rows if r.subject_id})
    if subj_id:
        exp_ids = [
            e.id for e in Experiment.query.filter_by(
                institution_id=institution_id, subject_id=subj_id
            ).all()
        ]
    elif matched_subj_ids and is_filtered:
        exp_ids = [
            e.id for e in Experiment.query.filter(
                Experiment.institution_id == institution_id,
                Experiment.subject_id.in_(matched_subj_ids),
            ).all()
        ]
    else:
        exp_ids = [
            e.id for e in Experiment.query.filter_by(institution_id=institution_id).all()
        ]

    scoped_sess_ids = []
    if ss_ids:
        scoped_sess_ids = [
            r[0] for r in db.session.query(LabSession.id).filter(
                LabSession.institution_id == institution_id,
                LabSession.section_subject_id.in_(ss_ids),
            ).all()
        ]

    year_date_min = None
    year_date_max = None
    if ay_id and ss_ids:
        from datetime import timedelta
        yr_sess_dates = [
            r[0] for r in db.session.query(LabSession.scheduled_at).filter(
                LabSession.institution_id == institution_id,
                LabSession.section_subject_id.in_(ss_ids),
                LabSession.scheduled_at.isnot(None),
            ).all()
        ]
        if yr_sess_dates:
            year_date_min = min(yr_sess_dates) - timedelta(days=45)
            year_date_max = max(yr_sess_dates) + timedelta(days=45)

    return {
        'is_filtered': is_filtered,
        'is_archived_year': is_archived_year,
        'year_date_min': year_date_min,
        'year_date_max': year_date_max,
        'student_ids': list(stu_ids),
        'section_ids': list(sec_ids),
        'section_subject_ids': ss_ids,
        'session_ids': scoped_sess_ids,
        'experiment_ids': exp_ids,
        'instructor_ids': instructor_ids,
        'subject_ids': matched_subj_ids,
    }
