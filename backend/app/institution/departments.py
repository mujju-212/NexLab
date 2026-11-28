"""
Institution Admin — Department management + Section CRUD completion.

Closes gaps identified in the earlier admin-capability audit:
  - Department Management (CRUD) — didn't exist at all before this file.
  - Section update / delete — only create + list existed before.
  - Assign Class Teacher to a section — no field/endpoint existed before.
"""
from flask import Blueprint, request, jsonify, g
from app.auth.utils import require_role
from app.extensions import db
from app.models.academic import Batch, Department, Section, SectionStudent, SectionSubject
from app.models.user import User
from app.institution.audit import write_audit

departments_bp = Blueprint('departments', __name__)


# ══════════════════════════════════════════════════════════════════════════════
# DEPARTMENTS
# ══════════════════════════════════════════════════════════════════════════════

@departments_bp.route('/departments', methods=['GET'])
@require_role('institution_admin', 'instructor')
def list_departments():
    from app.models.subject import Subject
    from sqlalchemy import func
    depts = Department.query.filter_by(institution_id=g.institution_id).order_by(Department.name).all()
    
    # Bulk aggregate distinct students per department (direct department_id OR via Section -> Batch)
    from collections import defaultdict
    dept_students = defaultdict(set)
    for did, uid in (
        db.session.query(User.department_id, User.id)
        .filter(User.institution_id == g.institution_id, User.role == 'student', User.department_id.isnot(None))
        .all()
    ):
        dept_students[did].add(uid)
    for did, uid in (
        db.session.query(Batch.department_id, SectionStudent.student_id)
        .join(Section, Section.batch_id == Batch.id)
        .join(SectionStudent, SectionStudent.section_id == Section.id)
        .filter(Batch.institution_id == g.institution_id, Batch.department_id.isnot(None))
        .all()
    ):
        dept_students[did].add(uid)
    stud_counts = {did: len(uids) for did, uids in dept_students.items()}
    subj_counts = dict(
        db.session.query(Subject.department_id, func.count(Subject.id))
        .filter(Subject.institution_id == g.institution_id, Subject.department_id.isnot(None))
        .group_by(Subject.department_id)
        .all()
    )

    res = []
    for d in depts:
        dd = d.to_dict()
        dd['students_count'] = stud_counts.get(d.id, 0)
        dd['subjects_count'] = subj_counts.get(d.id, 0)
        res.append(dd)
    return jsonify({'departments': res}), 200


@departments_bp.route('/departments', methods=['POST'])
@require_role('institution_admin')
def create_department():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object'}), 400
    raw_name = data.get('name', '')
    if not isinstance(raw_name, str) or not raw_name.strip():
        return jsonify({'error': 'name is required'}), 400
    name = raw_name.strip()
    raw_code = data.get('code')
    if raw_code is not None and not isinstance(raw_code, str):
        return jsonify({'error': 'code must be a string'}), 400
    if not name:
        return jsonify({'error': 'name is required'}), 400

    from sqlalchemy import func as sa_func
    norm_code = (raw_code or '').strip().upper() or None
    if norm_code and len(norm_code) > 20:
        return jsonify({'error': 'Department code must be 20 characters or fewer'}), 400
    raw_active = data.get('is_active', True)
    if not isinstance(raw_active, bool):
        return jsonify({'error': 'is_active must be a boolean'}), 400

    if Department.query.filter(
        Department.institution_id == g.institution_id,
        sa_func.lower(Department.name) == name.lower(),
    ).first():
        return jsonify({'error': 'A department with this name already exists'}), 409
    if norm_code and Department.query.filter(
        Department.institution_id == g.institution_id,
        sa_func.upper(Department.code) == norm_code,
    ).first():
        return jsonify({'error': 'A department with this code already exists'}), 409

    dept = Department(
        institution_id=g.institution_id,
        name=name,
        code=norm_code,
        description=data.get('description', '') if isinstance(data.get('description', ''), str) else '',
        color=data.get('color', '#7c3aed') if isinstance(data.get('color', '#7c3aed'), str) else '#7c3aed',
        is_active=raw_active,
    )
    from sqlalchemy.exc import IntegrityError
    try:
        db.session.add(dept)
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify({'error': 'A department with this name or code already exists'}), 409
    write_audit(g.user_id, g.institution_id, 'create_department', 'department',
                dept.id, f"Created department {dept.name}")
    d_dict = dept.to_dict()
    d_dict['students_count'] = 0
    d_dict['subjects_count'] = 0
    return jsonify({'department': d_dict}), 201


@departments_bp.route('/departments/<dept_id>', methods=['PATCH'])
@require_role('institution_admin')
def update_department(dept_id):
    dept = Department.query.filter_by(id=dept_id, institution_id=g.institution_id).first_or_404()
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object'}), 400
    from sqlalchemy.exc import IntegrityError
    if 'name' in data:
        if not isinstance(data['name'], str) or not data['name'].strip():
            return jsonify({'error': 'Department name must be a non-empty string'}), 400
        data['name'] = data['name'].strip()
    if 'is_active' in data and not isinstance(data['is_active'], bool):
        return jsonify({'error': 'is_active must be a boolean'}), 400
    from sqlalchemy import func as sa_func
    for _sf in ('code', 'description', 'color'):
        if _sf in data and data[_sf] is not None and not isinstance(data[_sf], str):
            return jsonify({'error': f'{_sf} must be a string'}), 400
    if 'code' in data:
        norm_code = (data['code'] or '').strip().upper() or None
        if norm_code and len(norm_code) > 20:
            return jsonify({'error': 'Department code must be 20 characters or fewer'}), 400
        if norm_code and Department.query.filter(
            Department.institution_id == g.institution_id,
            Department.id != dept.id,
            sa_func.upper(Department.code) == norm_code,
        ).first():
            return jsonify({'error': 'A department with this code already exists'}), 409
        data['code'] = norm_code
    if 'name' in data and Department.query.filter(
        Department.institution_id == g.institution_id,
        Department.id != dept.id,
        sa_func.lower(Department.name) == data['name'].lower(),
    ).first():
        return jsonify({'error': 'A department with this name already exists'}), 409
    for field in ('name', 'code', 'description', 'color', 'is_active'):
        if field in data:
            setattr(dept, field, data[field])
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify({'error': 'A department with this name or code already exists'}), 409
    write_audit(g.user_id, g.institution_id, 'update_department', 'department',
                dept.id, f"Updated department {dept.name}")
    from app.models.subject import Subject
    d_dict = dept.to_dict()
    d_dict['students_count'] = User.query.filter_by(institution_id=g.institution_id, department_id=dept.id, role='student').count()
    d_dict['subjects_count'] = Subject.query.filter_by(institution_id=g.institution_id, department_id=dept.id).count()
    return jsonify({'department': d_dict}), 200


@departments_bp.route('/departments/<dept_id>', methods=['DELETE'])
@require_role('institution_admin')
def delete_department(dept_id):
    dept = Department.query.filter_by(id=dept_id, institution_id=g.institution_id).first_or_404()

    from app.models.subject import Subject
    from app.models.academic import Batch

    users_in_use = User.query.filter_by(institution_id=g.institution_id, department_id=dept_id).count()
    subjects_in_use = Subject.query.filter_by(institution_id=g.institution_id, department_id=dept_id).count()
    batches_in_use = Batch.query.filter_by(institution_id=g.institution_id, department_id=dept_id).count()

    if users_in_use or subjects_in_use or batches_in_use:
        reasons = []
        if users_in_use:
            reasons.append(f"{users_in_use} user(s)")
        if subjects_in_use:
            reasons.append(f"{subjects_in_use} subject(s)")
        if batches_in_use:
            reasons.append(f"{batches_in_use} batch(es)")
        return jsonify({
            'error': f'Cannot delete: {" and ".join(reasons)} are still assigned to this department. Reassign them first.'
        }), 409

    from sqlalchemy.exc import IntegrityError
    name = dept.name
    try:
        db.session.delete(dept)
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify({'error': 'Department is still referenced by existing records and cannot be deleted'}), 409
    write_audit(g.user_id, g.institution_id, 'delete_department', 'department',
                dept_id, f"Deleted department {name}")
    return jsonify({'message': 'Department deleted'}), 200


# ══════════════════════════════════════════════════════════════════════════════
# SECTIONS — update / delete / class-teacher assignment
# (create + list already existed in institution/routes.py)
# ══════════════════════════════════════════════════════════════════════════════

@departments_bp.route('/sections/<section_id>', methods=['PATCH'])
@require_role('institution_admin')
def update_section(section_id):
    """
    Update a section's name and/or class teacher.
    Body: {"name": "B", "class_teacher_id": "<instructor user id>"}
    Pass class_teacher_id: null to unassign.
    """
    section = Section.query.filter_by(id=section_id, institution_id=g.institution_id).first_or_404()
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object'}), 400

    if 'name' in data:
        if not isinstance(data['name'], str) or not data['name'].strip():
            return jsonify({'error': 'Section name must be a non-empty string.'}), 400
        data['name'] = data['name'].strip()
        if len(data['name']) > 10:
            return jsonify({'error': 'Section name must be 10 characters or fewer.'}), 400
    if 'section_code' in data and data['section_code'] is not None:
        if not isinstance(data['section_code'], str):
            return jsonify({'error': 'section_code must be a string.'}), 400
        data['section_code'] = data['section_code'].strip()
        if len(data['section_code']) > 50:
            return jsonify({'error': 'section_code must be 50 characters or fewer.'}), 400
    if 'is_active' in data and not isinstance(data['is_active'], bool):
        return jsonify({'error': 'is_active must be a boolean.'}), 400
    if 'max_students' in data and data['max_students'] is not None:
        if isinstance(data['max_students'], bool):
            return jsonify({'error': 'max_students must be a positive integer.'}), 400
        try:
            ms_val = int(data['max_students'])
            if ms_val < 1 or ms_val > 10000:
                raise ValueError
            data['max_students'] = ms_val
        except (TypeError, ValueError):
            return jsonify({'error': 'max_students must be an integer between 1 and 10000.'}), 400
    for field in ('name', 'section_code', 'max_students', 'is_active'):
        if field in data:
            setattr(section, field, data[field])

    if 'batch_id' in data:
        raw_batch = data['batch_id']
        if not isinstance(raw_batch, str) or not raw_batch.strip():
            return jsonify({'error': 'batch_id must be a non-empty string.'}), 400
        batch = Batch.query.filter_by(
            id=raw_batch, institution_id=g.institution_id
        ).first()
        if not batch:
            return jsonify({'error': 'Selected batch was not found.'}), 404
        section.batch_id = batch.id

    if 'class_teacher_id' in data:
        teacher_id = data['class_teacher_id']
        if teacher_id is None or (isinstance(teacher_id, str) and not teacher_id.strip()):
            section.class_teacher_id = None
        elif not isinstance(teacher_id, str):
            return jsonify({'error': 'class_teacher_id must be a string'}), 400
        else:
            teacher = User.query.filter_by(
                id=teacher_id, institution_id=g.institution_id, role='instructor', is_active=True
            ).first()
            if not teacher:
                return jsonify({'error': 'class_teacher_id must be an active instructor in this institution'}), 400
            section.class_teacher_id = teacher.id

    from sqlalchemy import func as sa_func
    from sqlalchemy.exc import IntegrityError
    if Section.query.filter(
        Section.institution_id == g.institution_id,
        Section.batch_id == section.batch_id,
        Section.id != section.id,
        sa_func.lower(Section.name) == section.name.lower(),
    ).first():
        db.session.rollback()
        return jsonify({'error': 'A section with this name already exists in the batch.'}), 409

    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify({'error': 'A section with these details already exists.'}), 409
    write_audit(g.user_id, g.institution_id, 'update_section', 'section',
                section.id, f"Updated section {section.name}")
    sd = section.to_dict()
    sd['students_count'] = SectionStudent.query.filter_by(section_id=section.id).count()
    return jsonify({'section': sd}), 200


@departments_bp.route('/sections/<section_id>', methods=['DELETE'])
@require_role('institution_admin')
def delete_section(section_id):
    section = Section.query.filter_by(id=section_id, institution_id=g.institution_id).first_or_404()

    enrolled = SectionStudent.query.filter_by(section_id=section_id).count()
    assigned = SectionSubject.query.filter_by(section_id=section_id).count()
    if enrolled or assigned:
        return jsonify({
            'error': f'Cannot delete: section has {enrolled} enrolled student(s) and '
                     f'{assigned} subject assignment(s). Remove those first.'
        }), 409

    name = section.name
    db.session.delete(section)
    db.session.commit()
    write_audit(g.user_id, g.institution_id, 'delete_section', 'section',
                section_id, f"Deleted section {name}")
    return jsonify({'message': 'Section deleted'}), 200
