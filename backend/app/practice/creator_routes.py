"""
Independent Learner Creator Workspace API Routes
================================================
All endpoints require authentication and enforce strict per-user private isolation:
`PersonalCourse.creator_user_id == g.user_id` (courses are always visibility='private').

Mounted onto `practice_bp` (url_prefix='/api/practice'):
  GET    /api/practice/creator/courses
  POST   /api/practice/creator/courses
  GET    /api/practice/creator/courses/<course_id>
  PUT    /api/practice/creator/courses/<course_id>
  DELETE /api/practice/creator/courses/<course_id>
  POST   /api/practice/creator/courses/<course_id>/lessons
  PUT    /api/practice/creator/courses/<course_id>/lessons/<lesson_id>
  DELETE /api/practice/creator/courses/<course_id>/lessons/<lesson_id>
  POST   /api/practice/creator/courses/<course_id>/publish
"""
import copy
import re
from datetime import datetime

from flask import g, jsonify, request
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError

from app.auth.utils import require_auth
from app.extensions import db
from app.models.creator import (
    PersonalCourse,
    PersonalCourseLesson,
    PersonalCourseRevision,
    VALID_LESSON_TYPES,
)
from app.practice.routes import practice_bp


def _slugify(title: str) -> str:
    base = re.sub(r'[^a-z0-9]+', '-', (title or '').lower()).strip('-')[:180]
    return base or 'private-course'


def _unique_slug_for_user(user_id: str, title: str, exclude_course_id: str = None) -> str:
    base = _slugify(title)
    candidate = base
    attempt = 0
    while True:
        q = PersonalCourse.query.filter_by(creator_user_id=user_id, slug=candidate)
        if exclude_course_id:
            q = q.filter(PersonalCourse.id != exclude_course_id)
        if not q.first():
            return candidate
        attempt += 1
        suffix = f'-{attempt}'
        candidate = f'{base[:220 - len(suffix)]}{suffix}'


def _normalize_objectives(raw):
    if raw is None:
        return []
    if isinstance(raw, str):
        return [line.strip() for line in raw.splitlines() if line.strip()][:20]
    if isinstance(raw, list):
        return [str(item).strip() for item in raw if str(item).strip()][:20]
    return []


def _normalize_test_cases(raw):
    if not isinstance(raw, list):
        return []
    cleaned = []
    for item in raw[:50]:
        if isinstance(item, dict):
            cleaned.append({
                'input': str(item.get('input', '')),
                'expected': str(item.get('expected', '')),
                'hidden': bool(item.get('hidden', False)),
            })
    return cleaned


def _normalize_quiz_questions(raw):
    if not isinstance(raw, list):
        return []
    cleaned = []
    for item in raw[:50]:
        if not isinstance(item, dict):
            continue
        question_text = str(item.get('question', '')).strip()
        if not question_text:
            continue
        options = item.get('options') if isinstance(item.get('options'), list) else []
        options_clean = [str(o).strip() for o in options if str(o).strip()]
        cleaned.append({
            'question': question_text,
            'options': options_clean,
            'answer': item.get('answer', 0),
            'explanation': str(item.get('explanation', '')).strip(),
        })
    return cleaned


def _get_owned_course(course_id: str):
    """Return the PersonalCourse owned by g.user_id, or None (never leak others' private courses)."""
    return PersonalCourse.query.filter_by(id=course_id, creator_user_id=g.user_id).first()


# ── Courses CRUD ──────────────────────────────────────────────────────────────

@practice_bp.route('/creator/courses', methods=['GET'])
@require_auth
def creator_list_courses():
    courses = (
        PersonalCourse.query
        .filter_by(creator_user_id=g.user_id)
        .order_by(PersonalCourse.updated_at.desc(), PersonalCourse.created_at.desc())
        .all()
    )
    if not courses:
        return jsonify({'courses': []}), 200

    course_ids = [c.id for c in courses]
    counts = dict(
        db.session.query(PersonalCourseLesson.course_id, func.count(PersonalCourseLesson.id))
        .filter(PersonalCourseLesson.course_id.in_(course_ids))
        .group_by(PersonalCourseLesson.course_id)
        .all()
    )
    return jsonify({
        'courses': [c.to_dict(lesson_count=counts.get(c.id, 0)) for c in courses],
    }), 200


@practice_bp.route('/creator/courses', methods=['POST'])
@require_auth
def creator_create_course():
    body = request.get_json(silent=True) or {}
    title = str(body.get('title', '')).strip()
    if not title:
        return jsonify({'error': 'Course title is required.'}), 400
    if len(title) > 200:
        return jsonify({'error': 'Course title must be 200 characters or fewer.'}), 400

    language = str(body.get('language') or 'python').strip()[:40] or 'python'
    description = str(body.get('description') or '').strip()
    objectives = _normalize_objectives(body.get('objectives'))

    for _ in range(5):
        slug = _unique_slug_for_user(g.user_id, title)
        course = PersonalCourse(
            creator_user_id=g.user_id,
            title=title,
            slug=slug,
            description=description,
            objectives=objectives,
            language=language,
            visibility='private',  # Always private for independent learners
            status='draft',
            published_version=0,
        )
        db.session.add(course)
        try:
            db.session.commit()
            return jsonify({'course': course.to_dict(include_lessons=True, include_revisions=True)}), 201
        except IntegrityError:
            db.session.rollback()
    return jsonify({'error': 'Could not allocate a unique course slug. Please try again.'}), 409


@practice_bp.route('/creator/courses/<course_id>', methods=['GET'])
@require_auth
def creator_get_course(course_id):
    course = _get_owned_course(course_id)
    if not course:
        return jsonify({'error': 'Personal course not found.'}), 404
    return jsonify({'course': course.to_dict(include_lessons=True, include_revisions=True)}), 200


@practice_bp.route('/creator/courses/<course_id>', methods=['PUT'])
@require_auth
def creator_update_course(course_id):
    course = _get_owned_course(course_id)
    if not course:
        return jsonify({'error': 'Personal course not found.'}), 404

    body = request.get_json(silent=True) or {}
    new_title = None
    if 'title' in body:
        title = str(body.get('title') or '').strip()
        if not title:
            return jsonify({'error': 'Course title cannot be empty.'}), 400
        if len(title) > 200:
            return jsonify({'error': 'Course title must be 200 characters or fewer.'}), 400
        new_title = title

    new_description = str(body.get('description') or '').strip() if 'description' in body else None
    new_objectives = _normalize_objectives(body.get('objectives')) if 'objectives' in body else None
    new_language = (str(body.get('language') or '').strip()[:40] or None) if 'language' in body else None

    for _ in range(5):
        course = _get_owned_course(course_id)
        if not course:
            return jsonify({'error': 'Personal course not found.'}), 404
        if new_title is not None and new_title != course.title:
            course.title = new_title
            course.slug = _unique_slug_for_user(g.user_id, new_title, exclude_course_id=course.id)
        if new_description is not None:
            course.description = new_description
        if new_objectives is not None:
            course.objectives = new_objectives
        if new_language is not None:
            course.language = new_language

        # Always keep personal courses strictly private
        course.visibility = 'private'
        course.updated_at = datetime.utcnow()
        try:
            db.session.commit()
            return jsonify({'course': course.to_dict(include_lessons=True, include_revisions=True)}), 200
        except IntegrityError:
            db.session.rollback()
    return jsonify({'error': 'Could not allocate a unique course slug. Please try again.'}), 409


@practice_bp.route('/creator/courses/<course_id>', methods=['DELETE'])
@require_auth
def creator_delete_course(course_id):
    course = _get_owned_course(course_id)
    if not course:
        return jsonify({'error': 'Personal course not found.'}), 404
    db.session.delete(course)
    db.session.commit()
    return jsonify({'deleted': True, 'id': course_id}), 200


# ── Lessons CRUD ──────────────────────────────────────────────────────────────

@practice_bp.route('/creator/courses/<course_id>/lessons', methods=['POST'])
@require_auth
def creator_add_lesson(course_id):
    course = _get_owned_course(course_id)
    if not course:
        return jsonify({'error': 'Personal course not found.'}), 404

    body = request.get_json(silent=True) or {}
    title = str(body.get('title') or '').strip()
    if not title:
        return jsonify({'error': 'Lesson title is required.'}), 400
    if len(title) > 200:
        return jsonify({'error': 'Lesson title must be 200 characters or fewer.'}), 400

    lesson_type = str(body.get('lesson_type') or 'code').strip().lower()
    if lesson_type not in VALID_LESSON_TYPES:
        return jsonify({
            'error': f'Invalid lesson_type. Must be one of: {", ".join(VALID_LESSON_TYPES)}.'
        }), 400

    if 'order_index' in body and body.get('order_index') is not None:
        raw_order = body['order_index']
        if isinstance(raw_order, bool):
            return jsonify({'error': 'order_index must be an integer.'}), 400
        try:
            order_index = int(raw_order)
        except (TypeError, ValueError):
            return jsonify({'error': 'order_index must be an integer.'}), 400
    else:
        # Lock parent course row to serialize order_index assignment (no-op on SQLite).
        PersonalCourse.query.filter_by(id=course.id).with_for_update().first()
        max_order = (
            db.session.query(func.max(PersonalCourseLesson.order_index))
            .filter_by(course_id=course.id)
            .scalar()
        )
        order_index = 0 if max_order is None else int(max_order) + 1

    lesson = PersonalCourseLesson(
        course_id=course.id,
        order_index=order_index,
        title=title,
        lesson_type=lesson_type,
        content_markdown=str(body.get('content_markdown') or ''),
        starter_code=str(body.get('starter_code') or ''),
        reference_solution=str(body.get('reference_solution') or ''),
        test_cases=_normalize_test_cases(body.get('test_cases')),
        quiz_questions=_normalize_quiz_questions(body.get('quiz_questions')),
        simulation_path=str(body.get('simulation_path') or '').strip()[:300],
    )
    db.session.add(lesson)
    course.updated_at = datetime.utcnow()
    db.session.commit()
    return jsonify({'lesson': lesson.to_dict()}), 201


@practice_bp.route('/creator/courses/<course_id>/lessons/<lesson_id>', methods=['PUT'])
@require_auth
def creator_update_lesson(course_id, lesson_id):
    course = _get_owned_course(course_id)
    if not course:
        return jsonify({'error': 'Personal course not found.'}), 404

    lesson = PersonalCourseLesson.query.filter_by(id=lesson_id, course_id=course.id).first()
    if not lesson:
        return jsonify({'error': 'Lesson not found.'}), 404

    body = request.get_json(silent=True) or {}
    if 'title' in body:
        title = str(body.get('title') or '').strip()
        if not title:
            return jsonify({'error': 'Lesson title cannot be empty.'}), 400
        if len(title) > 200:
            return jsonify({'error': 'Lesson title must be 200 characters or fewer.'}), 400
        lesson.title = title

    if 'lesson_type' in body:
        lt = str(body.get('lesson_type') or '').strip().lower()
        if lt not in VALID_LESSON_TYPES:
            return jsonify({
                'error': f'Invalid lesson_type. Must be one of: {", ".join(VALID_LESSON_TYPES)}.'
            }), 400
        lesson.lesson_type = lt

    if 'order_index' in body and body.get('order_index') is not None:
        raw_order = body['order_index']
        if isinstance(raw_order, bool):
            return jsonify({'error': 'order_index must be an integer.'}), 400
        try:
            lesson.order_index = int(raw_order)
        except (TypeError, ValueError):
            return jsonify({'error': 'order_index must be an integer.'}), 400

    if 'content_markdown' in body:
        lesson.content_markdown = str(body.get('content_markdown') or '')
    if 'starter_code' in body:
        lesson.starter_code = str(body.get('starter_code') or '')
    if 'reference_solution' in body:
        lesson.reference_solution = str(body.get('reference_solution') or '')
    if 'test_cases' in body:
        lesson.test_cases = _normalize_test_cases(body.get('test_cases'))
    if 'quiz_questions' in body:
        lesson.quiz_questions = _normalize_quiz_questions(body.get('quiz_questions'))
    if 'simulation_path' in body:
        lesson.simulation_path = str(body.get('simulation_path') or '').strip()[:300]

    now = datetime.utcnow()
    lesson.updated_at = now
    course.updated_at = now
    db.session.commit()
    return jsonify({'lesson': lesson.to_dict()}), 200


@practice_bp.route('/creator/courses/<course_id>/lessons/<lesson_id>', methods=['DELETE'])
@require_auth
def creator_delete_lesson(course_id, lesson_id):
    course = _get_owned_course(course_id)
    if not course:
        return jsonify({'error': 'Personal course not found.'}), 404

    lesson = PersonalCourseLesson.query.filter_by(id=lesson_id, course_id=course.id).first()
    if not lesson:
        return jsonify({'error': 'Lesson not found.'}), 404

    db.session.delete(lesson)
    course.updated_at = datetime.utcnow()
    db.session.commit()
    return jsonify({'deleted': True, 'id': lesson_id}), 200


# ── Publish Immutable Revision ────────────────────────────────────────────────

@practice_bp.route('/creator/courses/<course_id>/publish', methods=['POST'])
@require_auth
def creator_publish_course(course_id):
    q = PersonalCourse.query.filter_by(id=course_id, creator_user_id=g.user_id)
    if db.engine.dialect.name != 'sqlite':
        q = q.with_for_update()
    course = q.first()
    if not course:
        return jsonify({'error': 'Personal course not found.'}), 404

    lessons = (
        course.lessons
        .order_by(PersonalCourseLesson.order_index.asc(), PersonalCourseLesson.created_at.asc())
        .all()
    )
    if not lessons:
        return jsonify({
            'error': 'Cannot publish an empty course. Add at least one lesson first.',
        }), 400

    validation_errors = []
    for idx, lesson in enumerate(lessons, start=1):
        if lesson.lesson_type == 'text':
            if not (lesson.content_markdown or '').strip():
                validation_errors.append(
                    f'Lesson {idx} ("{lesson.title}") is a text lesson and must include non-empty content_markdown.'
                )
        elif lesson.lesson_type == 'simulation':
            sim_path = (lesson.simulation_path or '').strip()
            if not sim_path or not sim_path.startswith('/simulations/') or '..' in sim_path:
                validation_errors.append(
                    f'Lesson {idx} ("{lesson.title}") is a simulation lesson and must include a valid simulation_path starting with /simulations/ and containing no "..".'
                )
        elif lesson.lesson_type == 'code':
            has_starter = bool((lesson.starter_code or '').strip())
            has_valid_test = isinstance(lesson.test_cases, list) and any(
                isinstance(tc, dict) and bool(str(tc.get('expected', '')).strip())
                for tc in lesson.test_cases
            )
            if not has_starter and not has_valid_test:
                validation_errors.append(
                    f'Lesson {idx} ("{lesson.title}") is a code lesson and must include starter_code or at least one test case with a non-empty expected value.'
                )
        elif lesson.lesson_type == 'quiz':
            questions = lesson.quiz_questions if isinstance(lesson.quiz_questions, list) else []
            if len(questions) == 0:
                validation_errors.append(
                    f'Lesson {idx} ("{lesson.title}") is a quiz lesson and must include at least one question.'
                )
            else:
                for q_idx, q_item in enumerate(questions, start=1):
                    if not isinstance(q_item, dict):
                        validation_errors.append(
                            f'Lesson {idx} ("{lesson.title}") question {q_idx} must be a valid object.'
                        )
                        continue
                    options = q_item.get('options') if isinstance(q_item.get('options'), list) else []
                    answer = q_item.get('answer')
                    if len(options) < 2:
                        validation_errors.append(
                            f'Lesson {idx} ("{lesson.title}") question {q_idx} must have at least 2 options.'
                        )
                    if not (isinstance(answer, int) and not isinstance(answer, bool)) or not (0 <= answer < len(options)):
                        validation_errors.append(
                            f'Lesson {idx} ("{lesson.title}") question {q_idx} must have a valid integer answer index within options range.'
                        )

    if validation_errors:
        return jsonify({
            'error': 'Course failed publish validation.',
            'details': validation_errors,
        }), 400

    existing_max_version = (
        db.session.query(func.max(PersonalCourseRevision.version_number))
        .filter_by(course_id=course.id)
        .scalar()
    ) or 0
    next_version = max(int(existing_max_version), int(course.published_version or 0)) + 1
    now = datetime.utcnow()
    snapshot = copy.deepcopy({
        'course_id': course.id,
        'title': course.title,
        'slug': course.slug,
        'description': course.description or '',
        'objectives': course.objectives if isinstance(course.objectives, list) else [],
        'language': course.language or 'python',
        'visibility': 'private',
        'version_number': next_version,
        'published_at': now.isoformat(),
        'lessons': [lesson.to_dict() for lesson in lessons],
    })

    revision = PersonalCourseRevision(
        course_id=course.id,
        version_number=next_version,
        snapshot_json=snapshot,
        published_at=now,
    )
    db.session.add(revision)
    course.published_version = next_version
    course.status = 'published'
    course.visibility = 'private'
    course.updated_at = now
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify({'error': 'Publish conflict, please retry.'}), 409

    return jsonify({
        'revision': revision.to_dict(include_snapshot=True),
        'course': course.to_dict(lesson_count=len(lessons)),
    }), 201


@practice_bp.route('/creator/courses/<course_id>/revisions/<int:version_number>', methods=['GET'])
@require_auth
def creator_get_revision(course_id, version_number):
    course = _get_owned_course(course_id)
    if not course:
        return jsonify({'error': 'Personal course not found.'}), 404
    revision = PersonalCourseRevision.query.filter_by(
        course_id=course.id, version_number=version_number
    ).first()
    if not revision:
        return jsonify({'error': 'Revision not found.'}), 404
    return jsonify({'revision': revision.to_dict(include_snapshot=True)}), 200
