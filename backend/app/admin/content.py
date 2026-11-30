"""
app/admin/content.py — Platform Admin: content control (Phase 3).

Gives the orphaned course-management capability a real home, plus problem
bank health. Every mutation is audited; reads never are.

  Courses   : list / create / update / publish / delete (delete blocked while
              learners have progress rows on the course's exercises)
  Exercises : add / update / delete under a course
  Problems  : health list (missing test cases, duplicate sources, disabled)
              + enable/disable
"""
from datetime import datetime
import json
import re
from pathlib import Path
from urllib.parse import urlparse

from flask import Blueprint, jsonify, request, g

from app.auth.utils import require_role
from app.extensions import db
from app.models.academic import AuditLog
from app.models.platform_content import PlatformCourse, PlatformExercise, PlatformProgress
from app.models.practice import Problem, PracticeTestCase, PracticeSubmission

admin_content_bp = Blueprint('admin_content', __name__)

_EXERCISE_TYPES = {'coding', 'mcq', 'reading', 'simulation'}
_CONTENT_BLOCK_TYPES = {'markdown', 'text', 'code', 'html', 'image', 'video', 'pdf', 'link'}
_BLOCK_CONTENT_FIELDS = {
    'markdown': 'md', 'text': 'html', 'code': 'code', 'html': 'html',
    'image': 'url', 'video': 'url', 'pdf': 'url', 'link': 'url',
}


def _is_safe_html_url(raw_url: str) -> bool:
    import html as _html
    decoded = raw_url
    for _ in range(3):
        next_decoded = _html.unescape(decoded)
        if next_decoded == decoded:
            break
        decoded = next_decoded
    # Strip ASCII control chars and whitespace used to bypass scheme checks (e.g. java\tscript:)
    compact = re.sub(r'[\x00-\x20\x7f]+', '', decoded).lower()
    if compact.startswith(('javascript:', 'vbscript:', 'data:', 'file:', '//')):
        return False
    parsed = urlparse(compact)
    if parsed.scheme and parsed.scheme not in ('http', 'https', 'mailto'):
        return False
    return True


def _sanitize_text_html(value: str) -> str:
    """Sanitize rich-text HTML: use nh3/bleach when installed, else strict HTMLParser allowlist."""
    try:
        import nh3
        return nh3.clean(
            value,
            tags={
                'a', 'abbr', 'b', 'blockquote', 'br', 'code', 'dd', 'del', 'div', 'dl', 'dt',
                'em', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'hr', 'i', 'img', 'li', 'ol', 'p',
                'pre', 's', 'span', 'strong', 'sub', 'sup', 'table', 'tbody', 'td', 'th', 'thead',
                'tr', 'u', 'ul',
            },
            attributes={
                '*': {'class', 'id', 'title'},
                'a': {'href', 'target', 'rel'},
                'img': {'src', 'alt', 'width', 'height'},
                'th': {'colspan', 'rowspan'},
                'td': {'colspan', 'rowspan'},
            },
            url_schemes={'http', 'https', 'mailto'},
        )
    except ImportError:
        pass
    try:
        import bleach
        cleaned = bleach.clean(
            value,
            tags=[
                'a', 'abbr', 'b', 'blockquote', 'br', 'code', 'dd', 'del', 'div', 'dl', 'dt',
                'em', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'hr', 'i', 'img', 'li', 'ol', 'p',
                'pre', 's', 'span', 'strong', 'sub', 'sup', 'table', 'tbody', 'td', 'th', 'thead',
                'tr', 'u', 'ul',
            ],
            attributes={
                '*': ['class', 'id', 'title'],
                'a': ['href', 'target', 'rel'],
                'img': ['src', 'alt', 'width', 'height'],
                'th': ['colspan', 'rowspan'],
                'td': ['colspan', 'rowspan'],
            },
            protocols=['http', 'https', 'mailto'],
            strip=True,
        )
        return cleaned
    except ImportError:
        pass

    import html as _html
    from html.parser import HTMLParser

    allowed_tags = {
        'a', 'abbr', 'b', 'blockquote', 'br', 'code', 'dd', 'del', 'div', 'dl', 'dt',
        'em', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'hr', 'i', 'img', 'li', 'ol', 'p',
        'pre', 's', 'span', 'strong', 'sub', 'sup', 'table', 'tbody', 'td', 'th', 'thead',
        'tr', 'u', 'ul',
    }
    void_tags = {'br', 'hr', 'img'}
    drop_content_tags = {
        'script', 'iframe', 'object', 'embed', 'style', 'link', 'meta', 'base',
        'svg', 'math', 'form', 'input', 'button', 'textarea', 'select', 'noscript',
    }
    allowed_attrs = {
        '*': {'class', 'id', 'title'},
        'a': {'href', 'target', 'rel'},
        'img': {'src', 'alt', 'width', 'height'},
        'th': {'colspan', 'rowspan'},
        'td': {'colspan', 'rowspan'},
    }
    url_attrs = {'href', 'src', 'action', 'formaction', 'xlink:href'}

    class _SafeHTMLSanitizer(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=True)
            self.parts = []
            self.drop_depth = 0
            self.open_tags = []

        def handle_starttag(self, tag, attrs):
            t = tag.lower()
            if t in drop_content_tags:
                self.drop_depth += 1
                return
            if self.drop_depth > 0 or t not in allowed_tags:
                return
            safe_attrs = []
            allowed = allowed_attrs.get('*', set()) | allowed_attrs.get(t, set())
            for k, v in attrs:
                if not k:
                    continue
                kl = k.lower().strip()
                if kl.startswith('on') or kl == 'style' or kl not in allowed:
                    continue
                val = '' if v is None else str(v)
                if kl in url_attrs and not _is_safe_html_url(val):
                    val = '#'
                safe_attrs.append(f' {kl}="{_html.escape(val, quote=True)}"')
            self.parts.append(f'<{t}{"".join(safe_attrs)}>')
            if t not in void_tags:
                self.open_tags.append(t)

        def handle_startendtag(self, tag, attrs):
            t = tag.lower()
            if t in drop_content_tags or self.drop_depth > 0 or t not in allowed_tags:
                return
            safe_attrs = []
            allowed = allowed_attrs.get('*', set()) | allowed_attrs.get(t, set())
            for k, v in attrs:
                if not k:
                    continue
                kl = k.lower().strip()
                if kl.startswith('on') or kl == 'style' or kl not in allowed:
                    continue
                val = '' if v is None else str(v)
                if kl in url_attrs and not _is_safe_html_url(val):
                    val = '#'
                safe_attrs.append(f' {kl}="{_html.escape(val, quote=True)}"')
            self.parts.append(f'<{t}{"".join(safe_attrs)} />')

        def handle_endtag(self, tag):
            t = tag.lower()
            if t in drop_content_tags:
                if self.drop_depth > 0:
                    self.drop_depth -= 1
                return
            if self.drop_depth > 0 or t not in allowed_tags or t in void_tags:
                return
            if t in self.open_tags:
                while self.open_tags:
                    opened = self.open_tags.pop()
                    self.parts.append(f'</{opened}>')
                    if opened == t:
                        break

        def handle_data(self, data):
            if self.drop_depth == 0:
                self.parts.append(_html.escape(data, quote=False))

        def handle_comment(self, data):
            return

        def get_html(self):
            while self.open_tags:
                self.parts.append(f'</{self.open_tags.pop()}>')
            return ''.join(self.parts)

    parser = _SafeHTMLSanitizer()
    parser.feed(value)
    parser.close()
    return parser.get_html()


def _validate_content_blocks(blocks):
    if blocks is None:
        return None
    if not isinstance(blocks, list) or len(blocks) > 40:
        return 'content_blocks must be an array of at most 40 lesson blocks.'
    try:
        if len(json.dumps(blocks, ensure_ascii=False).encode('utf-8')) > 1_000_000:
            return 'Lesson content is too large (maximum 1 MB).'
    except (TypeError, ValueError):
        return 'content_blocks must contain JSON-compatible values.'
    for index, block in enumerate(blocks, 1):
        if not isinstance(block, dict):
            return f'Lesson block {index} must be an object.'
        kind = block.get('module_type')
        if not isinstance(kind, str) or kind not in _CONTENT_BLOCK_TYPES:
            return f'Lesson block {index} has an unsupported type.'
        block_id = block.get('id')
        if block_id is not None and (not isinstance(block_id, str) or len(block_id) > 100):
            return f'Lesson block {index} id must be short text.'
        title = block.get('title', '')
        data = block.get('content_data', {})
        if not isinstance(title, str) or len(title) > 160:
            return f'Lesson block {index} title must be text up to 160 characters.'
        if not isinstance(data, dict):
            return f'Lesson block {index} content_data must be an object.'
        field = _BLOCK_CONTENT_FIELDS[kind]
        value = data.get(field, '')
        limit = 250_000 if field == 'html' else 120_000
        if not isinstance(value, str) or len(value) > limit:
            return f'Lesson block {index} {field} must be text up to {limit} characters.'
        if kind == 'text' and value:
            data[field] = _sanitize_text_html(value)
        if kind in {'image', 'video', 'pdf', 'link'} and value.strip():
            parsed = urlparse(value.strip())
            is_local = value.startswith('/') and not value.startswith('//') and '..' not in value.split('/')
            if parsed.scheme not in {'http', 'https'} and not is_local:
                return f'Lesson block {index} URL must be http(s) or a safe local path.'
        if 'language' in data and not isinstance(data['language'], str):
            return f'Lesson block {index} language must be text.'
    return None


def _validate_exercise(exercise):
    """Return a publish-blocking error for incomplete learner-facing content."""
    kind = exercise.exercise_type
    if kind not in _EXERCISE_TYPES:
        return 'Exercise type must be coding, mcq, reading, or simulation.'
    blocks = exercise.content_blocks or []
    invalid_blocks = _validate_content_blocks(blocks)
    if invalid_blocks:
        return invalid_blocks
    for index, block in enumerate(blocks, 1):
        if not (block.get('title') or '').strip():
            return f'Lesson block {index} needs a title before publishing.'
        field = _BLOCK_CONTENT_FIELDS[block['module_type']]
        if not block.get('content_data', {}).get(field, '').strip():
            return f'Lesson block {index} needs {field} content before publishing.'
    if kind in ('coding', 'reading') and not (exercise.description or '').strip():
        return 'Add a learner-facing description before publishing.'
    if kind == 'coding':
        cases = exercise.test_cases
        if not isinstance(cases, list) or not cases:
            return 'Coding exercises need at least one test case before publishing.'
        for index, case in enumerate(cases, 1):
            if not isinstance(case, dict) or 'input' not in case or 'expected' not in case:
                return f'Test case {index} must include input and expected values.'
            if not isinstance(case.get('input'), str) or not isinstance(case.get('expected'), str):
                return f'Test case {index} input and expected values must be text.'
        langs = exercise.allowed_languages
        if not isinstance(langs, list) or not langs or not all(isinstance(lang, str) and lang.strip() for lang in langs):
            return 'Choose at least one allowed language.'
    elif kind == 'mcq':
        options = exercise.mcq_options
        if not isinstance(options, list) or not 2 <= len(options) <= 4 or not all(isinstance(x, str) and x.strip() for x in options):
            return 'MCQ exercises need two to four non-empty options.'
        answer = (exercise.mcq_answer or '').strip().upper()
        if answer not in ('A', 'B', 'C', 'D') or ord(answer) - ord('A') >= len(options):
            return 'Choose a correct answer that matches one of the provided options.'
    elif kind == 'simulation':
        path = (exercise.simulation_path or '').strip()
        has_inline_html = any(
            block.get('module_type') == 'html' and
            (block.get('content_data', {}).get('html') or '').strip()
            for block in blocks
        )
        if not path and not has_inline_html:
            return 'Add inline HTML lesson content or choose a local /simulations/... .html file.'
        if path and (not path.startswith('/simulations/') or path == '/simulations/' or
                     '..' in path.split('/') or chr(92) in path or '%' in path or
                     '?' in path or '#' in path or not path.lower().endswith('.html')):
            return 'Simulation exercises need a safe local /simulations/... .html path.'
    return None


def _audit(action, detail, target_type, target_id, severity='medium'):
    db.session.add(AuditLog(
        institution_id=None, actor_id=g.user_id, action=action,
        target_type=target_type, target_id=target_id, detail=detail,
        module='Platform Content', severity=severity))


def _course_row(c, exercise_counts=None, solve_counts=None):
    if exercise_counts is None:
        exercise_counts = dict(db.session.query(
            PlatformExercise.course_id, db.func.count(PlatformExercise.id))
            .filter(PlatformExercise.course_id == c.id)
            .group_by(PlatformExercise.course_id).all())
    if solve_counts is None:
        solve_counts = dict(db.session.query(
            PlatformExercise.course_id, db.func.count(PlatformProgress.id))
            .join(PlatformExercise, PlatformProgress.exercise_id == PlatformExercise.id)
            .filter(PlatformExercise.course_id == c.id, PlatformProgress.status == 'solved')
            .group_by(PlatformExercise.course_id).all())
    return {
        'id': c.id, 'slug': c.slug, 'title': c.title, 'description': c.description,
        'difficulty': c.difficulty, 'language': c.language, 'tags': c.tags or [],
        'is_published': bool(c.is_published), 'order_index': c.order_index,
        'free_preview_count': c.free_preview_count if c.free_preview_count is not None else 3,
        'exercise_count': exercise_counts.get(c.id, 0),
        'solves_count': solve_counts.get(c.id, 0),
        'created_at': c.created_at.isoformat() + 'Z' if c.created_at else None,
    }


def _course_stats():
    ex_counts = dict(db.session.query(
        PlatformExercise.course_id, db.func.count(PlatformExercise.id))
        .group_by(PlatformExercise.course_id).all())
    solve_counts = dict(db.session.query(
        PlatformExercise.course_id, db.func.count(PlatformProgress.id))
        .join(PlatformExercise, PlatformProgress.exercise_id == PlatformExercise.id)
        .filter(PlatformProgress.status == 'solved')
        .group_by(PlatformExercise.course_id).all())
    return ex_counts, solve_counts


# ── courses ────────────────────────────────────────────────────────────────

def _bounded_int(value, default, minimum, maximum):
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        parsed = default
    return min(max(parsed, minimum), maximum)


@admin_content_bp.route('/content/courses', methods=['GET'])
@require_role('platform_admin')
def list_courses():
    page = _bounded_int(request.args.get('page'), 1, 1, 100_000)
    per_page = _bounded_int(request.args.get('per_page'), 50, 1, 100)
    ex_counts, solve_counts = _course_stats()
    q = PlatformCourse.query.order_by(
        PlatformCourse.order_index.asc(), PlatformCourse.created_at.asc(), PlatformCourse.id.asc()
    )
    total = q.count()
    courses = q.paginate(page=page, per_page=per_page, error_out=False).items
    return jsonify({
        'total': total,
        'page': page,
        'per_page': per_page,
        'pages': max(1, -(-total // per_page)),
        'courses': [_course_row(c, ex_counts, solve_counts) for c in courses],
    }), 200


@admin_content_bp.route('/content/courses', methods=['POST'])
@require_role('platform_admin')
def create_course():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'A JSON object is required.'}), 400
    title, slug = data.get('title'), data.get('slug')
    if not isinstance(title, str) or not title.strip() or not isinstance(slug, str) or not slug.strip():
        return jsonify({'error': 'title and slug are required.'}), 400
    title, slug = title.strip(), slug.strip()
    if len(slug) > 80 or not slug.replace('-', '').replace('_', '').isalnum() or any(ch.isspace() for ch in slug):
        return jsonify({'error': 'slug must be at most 80 characters and contain only letters, numbers, hyphens, and underscores.'}), 400
    for field in ('description', 'difficulty', 'language'):
        if field in data and data[field] is not None and not isinstance(data[field], str):
            return jsonify({'error': f'{field} must be text.'}), 400
    difficulty = data.get('difficulty', 'beginner')
    if difficulty not in {'beginner', 'intermediate', 'advanced'}:
        return jsonify({'error': 'difficulty must be beginner, intermediate, or advanced.'}), 400
    raw_lang = data.get('language')
    if raw_lang is not None:
        language = raw_lang.strip()
        if not language:
            return jsonify({'error': 'language cannot be empty.'}), 400
        if len(language) > 20:
            return jsonify({'error': 'language must be at most 20 characters.'}), 400
    else:
        language = 'python'
    tags = data.get('tags', [])
    if not isinstance(tags, list) or not all(isinstance(tag, str) for tag in tags):
        return jsonify({'error': 'tags must be an array of text values.'}), 400
    if 'is_published' in data and not isinstance(data['is_published'], bool):
        return jsonify({'error': 'is_published must be a boolean.'}), 400
    if data.get('is_published', False):
        return jsonify({'error': 'Create the course as a draft, add a complete exercise, then publish it.'}), 400
    def _is_ascii_int(v, allow_neg=False):
        if isinstance(v, bool):
            return False
        if isinstance(v, int):
            return True if allow_neg else v >= 0
        if isinstance(v, str):
            s = v.strip()
            if allow_neg and s.startswith('-'):
                s = s[1:]
            return bool(s) and s.isascii() and s.isdigit()
        return False
    order_value = data.get('order_index', 0)
    if not _is_ascii_int(order_value, allow_neg=False) or int(order_value) > 2147483647:
        return jsonify({'error': 'order_index must be an integer between 0 and 2147483647.'}), 400
    raw_fpc = data.get('free_preview_count', 3)
    if raw_fpc is None:
        free_preview_count = 3
    elif isinstance(raw_fpc, bool) or not isinstance(raw_fpc, int):
        return jsonify({'error': 'free_preview_count must be an integer.'}), 400
    else:
        free_preview_count = min(max(raw_fpc, 0), 50)
    if PlatformCourse.query.filter_by(slug=slug).first():
        return jsonify({'error': 'Slug already exists.'}), 409
    course = PlatformCourse(
        slug=slug, title=title, description=data.get('description'),
        difficulty=difficulty, tags=data.get('tags') or [],
        language=language, order_index=int(data.get('order_index') or 0),
        free_preview_count=free_preview_count,
        is_published=bool(data.get('is_published', False)),
    )
    from sqlalchemy.exc import IntegrityError
    try:
        db.session.add(course)
        db.session.flush()
        _audit('admin.content.course_create', f'Created platform course {title!r} ({slug})',
               'course', course.id)
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify({'error': 'Slug already exists.'}), 409
    return jsonify({'course': _course_row(course)}), 201


@admin_content_bp.route('/content/courses/<course_id>', methods=['PATCH'])
@require_role('platform_admin')
def update_course(course_id):
    course = PlatformCourse.query.get(course_id)
    if not course:
        return jsonify({'error': 'Course not found.'}), 404
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'A JSON object is required.'}), 400
    nullable_fields = {'description'}
    for field in ('title', 'description', 'difficulty', 'language'):
        if field in data and (data[field] is None and field not in nullable_fields or
                              data[field] is not None and not isinstance(data[field], str)):
            return jsonify({'error': f'{field} must be text.'}), 400
    if 'title' in data and data['title'] is not None and not data['title'].strip():
        return jsonify({'error': 'title cannot be empty.'}), 400
    if 'difficulty' in data and data['difficulty'] not in {'beginner', 'intermediate', 'advanced'}:
        return jsonify({'error': 'difficulty must be beginner, intermediate, or advanced.'}), 400
    if 'language' in data:
        if not data['language'].strip():
            return jsonify({'error': 'language cannot be empty.'}), 400
        if len(data['language'].strip()) > 20:
            return jsonify({'error': 'language must be at most 20 characters.'}), 400
    if 'tags' in data and data['tags'] is not None and (
        not isinstance(data['tags'], list) or not all(isinstance(tag, str) for tag in data['tags'])
    ):
        return jsonify({'error': 'tags must be an array of text values.'}), 400
    _ord = data.get('order_index')
    if 'order_index' in data and _ord is not None and (
        isinstance(_ord, bool) or not (
            (isinstance(_ord, int) and _ord >= 0)
            or (isinstance(_ord, str) and bool(_ord.strip()) and _ord.strip().isascii() and _ord.strip().isdigit())
        )
    ):
        return jsonify({'error': 'order_index must be a non-negative integer.'}), 400
    if 'is_published' in data and not isinstance(data['is_published'], bool):
        return jsonify({'error': 'is_published must be a boolean.'}), 400
    changed = []
    for field in ('title', 'description', 'difficulty', 'language'):
        if field in data and (data[field] is not None or field == 'description'):
            value = data[field].strip() if field in ('title', 'language') and data[field] is not None else data[field]
            setattr(course, field, value); changed.append(field)
    if 'tags' in data and data['tags'] is not None:
        course.tags = data['tags']; changed.append('tags')
    if 'order_index' in data and data['order_index'] is not None:
        _ord_int = int(data['order_index'])
        if _ord_int > 2147483647:
            return jsonify({'error': 'order_index must be at most 2147483647.'}), 400
        course.order_index = _ord_int; changed.append('order_index')
    if 'is_published' in data:
        if not isinstance(data['is_published'], bool):
            return jsonify({'error': 'is_published must be a boolean.'}), 400
        if data['is_published']:
            published_exercises = PlatformExercise.query.filter_by(
                course_id=course.id, is_published=True).order_by(PlatformExercise.order_index.asc()).all()
            if not published_exercises:
                return jsonify({'error': 'Publish at least one complete exercise before publishing the course.'}), 400
            for exercise in published_exercises:
                invalid = _validate_exercise(exercise)
                if invalid:
                    return jsonify({'error': f'Exercise “{exercise.title}” is incomplete: {invalid}'}), 400
        course.is_published = data['is_published']; changed.append('is_published')
    if 'free_preview_count' in data:
        fpc = data['free_preview_count']
        if fpc is None:
            fpc_val = 3
        elif isinstance(fpc, bool) or not isinstance(fpc, int):
            return jsonify({'error': 'free_preview_count must be an integer.'}), 400
        else:
            fpc_val = min(max(fpc, 0), 50)
        course.free_preview_count = fpc_val
        changed.append(f'free_preview_count={fpc_val}')
    if not changed:
        return jsonify({'error': 'Nothing to update.'}), 400
    _audit('admin.content.course_update',
           f'Updated course {course.slug!r}: {", ".join(changed)}', 'course', course.id)
    db.session.commit()
    return jsonify({'course': _course_row(course)}), 200


@admin_content_bp.route('/content/courses/<course_id>', methods=['DELETE'])
@require_role('platform_admin')
def delete_course(course_id):
    course = PlatformCourse.query.get(course_id)
    if not course:
        return jsonify({'error': 'Course not found.'}), 404
    ex_ids = [e.id for e in PlatformExercise.query.filter_by(course_id=course.id).all()]
    progress = PlatformProgress.query.filter(
        PlatformProgress.exercise_id.in_(ex_ids)).count() if ex_ids else 0
    if progress > 0:
        return jsonify({
            'error': f'Cannot delete: {progress} learner progress row(s) reference this course. '
                     'Unpublish it instead.',
        }), 409
    PlatformExercise.query.filter_by(course_id=course.id).delete(synchronize_session=False)
    db.session.delete(course)
    _audit('admin.content.course_delete', f'Deleted platform course {course.slug!r}',
           'course', course_id, severity='high')
    db.session.commit()
    return jsonify({'deleted': True}), 200


# ── exercises ──────────────────────────────────────────────────────────────

def _ex_row(e):
    return {
        'id': e.id, 'course_id': e.course_id, 'order_index': e.order_index,
        'title': e.title, 'description': e.description, 'exercise_type': e.exercise_type,
        'difficulty': e.difficulty, 'xp_reward': e.xp_reward,
        'tags': e.tags or [], 'solves_count': e.solves_count or 0,
        'is_published': bool(e.is_published),
        'test_case_count': len(e.test_cases or []),
        'test_cases': e.test_cases or [],
        'content_blocks': e.content_blocks or [],
        'mcq_options': e.mcq_options,
        'mcq_answer': e.mcq_answer,
        'mcq_explanation': e.mcq_explanation,
        'starter_code': e.starter_code,
        'allowed_languages': e.allowed_languages,
        'simulation_path': e.simulation_path,
        'hint_text': e.hint_text,
    }


@admin_content_bp.route('/content/courses/<course_id>/exercises', methods=['GET'])
@require_role('platform_admin')
def list_exercises(course_id):
    if not PlatformCourse.query.get(course_id):
        return jsonify({'error': 'Course not found.'}), 404
    page = _bounded_int(request.args.get('page'), 1, 1, 100_000)
    per_page = _bounded_int(request.args.get('per_page'), 50, 1, 100)
    q = PlatformExercise.query.filter_by(course_id=course_id) \
        .order_by(PlatformExercise.order_index.asc(), PlatformExercise.created_at.asc(), PlatformExercise.id.asc())
    total = q.count()
    exs = q.paginate(page=page, per_page=per_page, error_out=False).items
    return jsonify({
        'total': total,
        'page': page,
        'per_page': per_page,
        'pages': max(1, -(-total // per_page)),
        'exercises': [_ex_row(e) for e in exs],
    }), 200


@admin_content_bp.route('/content/courses/<course_id>/exercises', methods=['POST'])
@require_role('platform_admin')
def create_exercise(course_id):
    course = PlatformCourse.query.get(course_id)
    if not course:
        return jsonify({'error': 'Course not found.'}), 404
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'A JSON object is required.'}), 400
    title = data.get('title')
    if not isinstance(title, str) or not title.strip():
        return jsonify({'error': 'title is required.'}), 400
    title = title.strip()
    for field in ('description', 'hint_text', 'difficulty', 'mcq_answer', 'mcq_explanation', 'simulation_path'):
        if field in data and data[field] is not None and not isinstance(data[field], str):
            return jsonify({'error': f'{field} must be text.'}), 400
    exercise_type = data.get('exercise_type') or 'coding'
    if not isinstance(exercise_type, str) or exercise_type not in _EXERCISE_TYPES:
        return jsonify({'error': 'exercise_type must be coding, mcq, reading, or simulation.'}), 400
    difficulty = data.get('difficulty') or 'easy'
    if difficulty not in {'easy', 'medium', 'hard'}:
        return jsonify({'error': 'difficulty must be easy, medium, or hard.'}), 400
    for field in ('test_cases', 'allowed_languages', 'mcq_options', 'tags'):
        if field in data and data[field] is not None and not isinstance(data[field], list):
            return jsonify({'error': f'{field} must be an array.'}), 400
    test_cases = data.get('test_cases', [])
    content_blocks = data.get('content_blocks', [])
    block_error = _validate_content_blocks(content_blocks)
    if block_error:
        return jsonify({'error': block_error}), 400
    allowed_languages = data.get('allowed_languages', ['python'])
    if not isinstance(test_cases, list) or not isinstance(allowed_languages, list):
        return jsonify({'error': 'test_cases and allowed_languages must be arrays.'}), 400
    if not all(isinstance(x, str) for x in allowed_languages):
        return jsonify({'error': 'allowed_languages must contain only text values.'}), 400
    if not all(isinstance(x, str) for x in (data.get('mcq_options') or [])):
        return jsonify({'error': 'mcq_options must contain only text values.'}), 400
    if not all(isinstance(x, str) for x in (data.get('tags') or [])):
        return jsonify({'error': 'tags must contain only text values.'}), 400
    if not all(isinstance(tc, dict) and isinstance(tc.get('input'), str) and isinstance(tc.get('expected'), str)
               and ('hidden' not in tc or isinstance(tc['hidden'], bool)) for tc in test_cases):
        return jsonify({'error': 'Each test case must have text input and expected values, with an optional boolean hidden flag.'}), 400
    starter_code = data.get('starter_code')
    if starter_code is not None and (not isinstance(starter_code, dict) or not all(
        isinstance(k, str) and isinstance(v, str) for k, v in starter_code.items()
    )):
        return jsonify({'error': 'starter_code must be an object of language-to-code text values.'}), 400
    if data.get('mcq_answer') not in (None, '', 'A', 'B', 'C', 'D', 'a', 'b', 'c', 'd'):
        return jsonify({'error': 'mcq_answer must be A, B, C, or D.'}), 400
    published = data.get('is_published', False)
    if not isinstance(published, bool):
        return jsonify({'error': 'is_published must be a boolean.'}), 400
    for field in ('xp_reward', 'order_index'):
        value = data.get(field)
        if field in data and value is not None:
            _s = value.strip() if isinstance(value, str) else ''
            if _s.startswith('-'):
                _s = _s[1:]
            _ok = (isinstance(value, int) and not isinstance(value, bool)) or (isinstance(value, str) and bool(_s) and _s.isascii() and _s.isdigit())
            if not _ok:
                return jsonify({'error': f'{field} must be an integer.'}), 400
    try:
        xp_reward = int(data.get('xp_reward', 10))
        if data.get('order_index') is None:
            last_order = db.session.query(db.func.max(PlatformExercise.order_index)).filter_by(course_id=course_id).scalar()
            order_index = (last_order if last_order is not None else -1) + 1
        else:
            order_index = int(data['order_index'])
    except (TypeError, ValueError):
        return jsonify({'error': 'xp_reward and order_index must be integers.'}), 400
    if not 0 <= xp_reward <= 10000:
        return jsonify({'error': 'xp_reward must be between 0 and 10000.'}), 400
    if not 0 <= order_index <= 2147483647:
        return jsonify({'error': 'order_index must be between 0 and 2147483647.'}), 400
    ex = PlatformExercise(
        course_id=course_id, title=title,
        order_index=order_index,
        description=data.get('description'),
        hint_text=data.get('hint_text'),
        exercise_type=exercise_type,
        difficulty=data.get('difficulty') or 'easy',
        xp_reward=xp_reward,
        starter_code=data.get('starter_code'),
        allowed_languages=allowed_languages,
        test_cases=test_cases,
        content_blocks=content_blocks,
        mcq_options=data.get('mcq_options'),
        mcq_answer=(data.get('mcq_answer') or '').upper() or None,
        mcq_explanation=data.get('mcq_explanation'),
        simulation_path=data.get('simulation_path'),
        tags=data.get('tags') or [],
        is_published=published,
    )
    if published:
        invalid = _validate_exercise(ex)
        if invalid:
            return jsonify({'error': invalid}), 400
    db.session.add(ex)
    db.session.flush()
    _audit('admin.content.exercise_create',
           f'Added exercise {title!r} to course {course.slug!r}', 'exercise', ex.id)
    db.session.commit()
    return jsonify({'exercise': _ex_row(ex)}), 201


@admin_content_bp.route('/content/exercises/<exercise_id>', methods=['PATCH'])
@require_role('platform_admin')
def update_exercise(exercise_id):
    ex = PlatformExercise.query.get(exercise_id)
    if not ex:
        return jsonify({'error': 'Exercise not found.'}), 404
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'A JSON object is required.'}), 400
    string_fields = ('title', 'description', 'hint_text', 'exercise_type', 'difficulty', 'mcq_explanation', 'simulation_path')
    nullable_text_fields = {'description', 'hint_text', 'mcq_explanation', 'simulation_path'}
    for field in string_fields:
        if field in data and (data[field] is None and field not in nullable_text_fields or
                              data[field] is not None and not isinstance(data[field], str)):
            return jsonify({'error': f'{field} must be text.'}), 400
    if 'title' in data and data['title'] is not None and not data['title'].strip():
        return jsonify({'error': 'title cannot be empty.'}), 400
    if 'exercise_type' in data and data['exercise_type'] not in _EXERCISE_TYPES:
        return jsonify({'error': 'exercise_type must be coding, mcq, reading, or simulation.'}), 400
    if 'difficulty' in data and data['difficulty'] not in {'easy', 'medium', 'hard'}:
        return jsonify({'error': 'difficulty must be easy, medium, or hard.'}), 400
    for field in ('allowed_languages', 'test_cases', 'mcq_options', 'tags'):
        if field in data and not isinstance(data[field], list):
            return jsonify({'error': f'{field} must be an array.'}), 400
    if 'allowed_languages' in data and data['allowed_languages'] is not None and not all(isinstance(x, str) for x in data['allowed_languages']):
        return jsonify({'error': 'allowed_languages must contain only text values.'}), 400
    if 'tags' in data and data['tags'] is not None and not all(isinstance(x, str) for x in data['tags']):
        return jsonify({'error': 'tags must contain only text values.'}), 400
    if 'mcq_options' in data and data['mcq_options'] is not None and not all(isinstance(x, str) for x in data['mcq_options']):
        return jsonify({'error': 'mcq_options must contain only text values.'}), 400
    if 'test_cases' in data and data['test_cases'] is not None and not all(
        isinstance(tc, dict) and isinstance(tc.get('input'), str) and isinstance(tc.get('expected'), str)
        and ('hidden' not in tc or isinstance(tc['hidden'], bool)) for tc in data['test_cases']
    ):
        return jsonify({'error': 'Each test case must have text input and expected values, with an optional boolean hidden flag.'}), 400
    if 'content_blocks' in data:
        block_error = _validate_content_blocks(data['content_blocks'])
        if block_error:
            return jsonify({'error': block_error}), 400
    if 'starter_code' in data and (
        not isinstance(data['starter_code'], dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in data['starter_code'].items())
    ):
        return jsonify({'error': 'starter_code must be an object of language-to-code text values.'}), 400
    if 'mcq_answer' in data and (data['mcq_answer'] is not None and not isinstance(data['mcq_answer'], str) or data['mcq_answer'] not in (None, '', 'A', 'B', 'C', 'D', 'a', 'b', 'c', 'd')):
        return jsonify({'error': 'mcq_answer must be A, B, C, or D.'}), 400
    if 'is_published' in data and not isinstance(data['is_published'], bool):
        return jsonify({'error': 'is_published must be a boolean.'}), 400
    for field in ('xp_reward', 'order_index'):
        value = data.get(field)
        if field in data and value is not None:
            _s = value.strip() if isinstance(value, str) else ''
            if _s.startswith('-'):
                _s = _s[1:]
            _ok = (isinstance(value, int) and not isinstance(value, bool)) or (isinstance(value, str) and bool(_s) and _s.isascii() and _s.isdigit())
            if not _ok:
                return jsonify({'error': f'{field} must be an integer.'}), 400
    changed = []
    for field in ('title', 'description', 'hint_text', 'exercise_type', 'difficulty',
                  'starter_code', 'allowed_languages', 'test_cases', 'content_blocks',
                  'mcq_options', 'mcq_explanation', 'simulation_path', 'tags'):
        if field in data and (data[field] is not None or field in nullable_text_fields):
            value = data[field].strip() if field == 'title' and data[field] is not None else data[field]
            setattr(ex, field, value); changed.append(field)
    if 'mcq_answer' in data:
        ex.mcq_answer = str(data['mcq_answer'] or '').upper() or None
        changed.append('mcq_answer')
    for field in ('xp_reward', 'order_index'):
        if field in data and data[field] is not None:
            try:
                value = int(data[field])
            except (TypeError, ValueError):
                return jsonify({'error': f'{field} must be an integer.'}), 400
            if field == 'xp_reward' and not 0 <= value <= 10000:
                return jsonify({'error': 'xp_reward must be between 0 and 10000.'}), 400
            if field == 'order_index' and not 0 <= value <= 2147483647:
                return jsonify({'error': 'order_index must be between 0 and 2147483647.'}), 400
            setattr(ex, field, value); changed.append(field)
    if 'is_published' in data:
        if not isinstance(data['is_published'], bool):
            return jsonify({'error': 'is_published must be a boolean.'}), 400
        if ex.is_published and not data['is_published']:
            course = PlatformCourse.query.get(ex.course_id)
            remaining = PlatformExercise.query.filter(
                PlatformExercise.course_id == ex.course_id,
                PlatformExercise.is_published.is_(True),
                PlatformExercise.id != ex.id,
            ).count()
            if course and course.is_published and remaining == 0:
                return jsonify({'error': 'Unpublish the course or publish another exercise before unpublishing this one.'}), 409
        ex.is_published = data['is_published']; changed.append('is_published')
    if ex.is_published:
        invalid = _validate_exercise(ex)
        if invalid:
            return jsonify({'error': invalid}), 400
    if not changed:
        return jsonify({'error': 'Nothing to update.'}), 400
    _audit('admin.content.exercise_update',
           f'Updated exercise {ex.title!r}: {", ".join(changed)}', 'exercise', ex.id)
    db.session.commit()
    return jsonify({'exercise': _ex_row(ex)}), 200


@admin_content_bp.route('/content/exercises/<exercise_id>/publish', methods=['PATCH'])
@require_role('platform_admin')
def toggle_exercise_publish(exercise_id):
    ex = PlatformExercise.query.get(exercise_id)
    if not ex:
        return jsonify({'error': 'Exercise not found.'}), 404
    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict):
        return jsonify({'error': 'A JSON object is required.'}), 400
    if 'is_published' in data:
        if not isinstance(data['is_published'], bool):
            return jsonify({'error': 'is_published must be a boolean.'}), 400
        target = data['is_published']
    else:
        target = not bool(ex.is_published)
    if ex.is_published and not target:
        course = PlatformCourse.query.get(ex.course_id)
        remaining = PlatformExercise.query.filter(
            PlatformExercise.course_id == ex.course_id,
            PlatformExercise.is_published.is_(True),
            PlatformExercise.id != ex.id,
        ).count()
        if course and course.is_published and remaining == 0:
            return jsonify({'error': 'Unpublish the course or publish another exercise before unpublishing this one.'}), 409
    if target:
        invalid = _validate_exercise(ex)
        if invalid:
            return jsonify({'error': invalid}), 400
    ex.is_published = target
    _audit('admin.content.exercise_publish' if target else 'admin.content.exercise_unpublish',
           f'{"Published" if target else "Unpublished"} exercise {ex.title!r}',
           'exercise', ex.id)
    db.session.commit()
    return jsonify({'exercise': _ex_row(ex)}), 200


@admin_content_bp.route('/content/exercises/<exercise_id>', methods=['DELETE'])
@require_role('platform_admin')
def delete_exercise(exercise_id):
    ex = PlatformExercise.query.get(exercise_id)
    if not ex:
        return jsonify({'error': 'Exercise not found.'}), 404
    progress = PlatformProgress.query.filter_by(exercise_id=exercise_id).count()
    if progress > 0:
        return jsonify({
            'error': f'Cannot delete: {progress} learner progress row(s) reference this exercise.',
        }), 409
    course = PlatformCourse.query.get(ex.course_id)
    remaining_published = PlatformExercise.query.filter(
        PlatformExercise.course_id == ex.course_id,
        PlatformExercise.is_published.is_(True),
        PlatformExercise.id != ex.id,
    ).count()
    if ex.is_published and course and course.is_published and remaining_published == 0:
        return jsonify({'error': 'Unpublish the course or publish another exercise before deleting its last published exercise.'}), 409
    db.session.delete(ex)
    _audit('admin.content.exercise_delete', f'Deleted exercise {ex.title!r}',
           'exercise', exercise_id, severity='high')
    db.session.commit()
    return jsonify({'deleted': True}), 200


# ── bundled simulation HTML source ─────────────────────────────────────────

_SIMULATION_ROOT = Path(__file__).resolve().parents[3] / 'frontend' / 'public' / 'simulations'


@admin_content_bp.route('/content/simulation-assets', methods=['GET'])
@require_role('platform_admin')
def list_simulation_assets():
    if not _SIMULATION_ROOT.is_dir():
        return jsonify({'assets': []}), 200
    assets = []
    for file_path in sorted(_SIMULATION_ROOT.rglob('*.html')):
        resolved = file_path.resolve()
        if _SIMULATION_ROOT.resolve() not in resolved.parents or not resolved.is_file():
            continue
        relative = resolved.relative_to(_SIMULATION_ROOT.resolve()).as_posix()
        assets.append({'path': f'/simulations/{relative}', 'name': relative})
    return jsonify({'assets': assets}), 200


@admin_content_bp.route('/content/simulation-assets/source', methods=['GET'])
@require_role('platform_admin')
def get_simulation_asset_source():
    raw_path = request.args.get('path', '')
    if (not raw_path.startswith('/simulations/') or raw_path.startswith('//') or
            '..' in raw_path.split('/') or chr(92) in raw_path or '%' in raw_path or
            '?' in raw_path or '#' in raw_path or not raw_path.lower().endswith('.html')):
        return jsonify({'error': 'Choose a safe /simulations/... .html file.'}), 400
    root = _SIMULATION_ROOT.resolve()
    candidate = (root / raw_path[len('/simulations/'):]).resolve()
    if root not in candidate.parents or not candidate.is_file() or candidate.suffix.lower() != '.html':
        return jsonify({'error': 'Simulation file not found.'}), 404
    try:
        if candidate.stat().st_size > 250_000:
            return jsonify({'error': 'This simulation file is too large to import (maximum 250 KB).'}), 413
        html = candidate.read_text(encoding='utf-8')
    except (OSError, UnicodeError):
        return jsonify({'error': 'Simulation source could not be read as UTF-8 text.'}), 400
    return jsonify({'path': raw_path, 'html': html}), 200


# ── problem bank health ────────────────────────────────────────────────────

@admin_content_bp.route('/content/problems', methods=['GET'])
@require_role('platform_admin')
def problem_bank_health():
    """?filter=all|no_tests|disabled|zero_solves&page=&per_page="""
    filt = request.args.get('filter') or 'all'
    if filt not in {'all', 'no_tests', 'disabled', 'zero_solves'}:
        return jsonify({'error': 'filter must be all, no_tests, disabled, or zero_solves.'}), 400
    try:
        try:
            page = min(max(1, int(request.args.get('page', 1) or 1)), 10000)
        except (TypeError, ValueError):
            page = 1
        try:
            per_page = min(max(1, int(request.args.get('per_page', 25) or 25)), 100)
        except (TypeError, ValueError):
            per_page = 25
    except (TypeError, ValueError):
        return jsonify({'error': 'page and per_page must be integers.'}), 400

    q = Problem.query
    if filt == 'disabled':
        q = q.filter_by(is_active=False)
    elif filt == 'no_tests':
        q = (q.filter(~Problem.id.in_(db.session.query(PracticeTestCase.problem_id).distinct())))
    elif filt == 'zero_solves':
        q = (q.filter(Problem.is_active.is_(True))
              .filter(~Problem.id.in_(
                  db.session.query(PracticeSubmission.problem_id)
                  .filter(PracticeSubmission.status == 'Accepted',
                          PracticeSubmission.is_run.is_(False)).distinct())))

    total = q.count()
    rows = q.order_by(Problem.created_at.desc()) \
            .paginate(page=page, per_page=per_page, error_out=False).items

    # summary counts for the filter badges
    no_tests = db.session.query(Problem.id).filter(~Problem.id.in_(
        db.session.query(PracticeTestCase.problem_id).distinct())).count()
    disabled = Problem.query.filter_by(is_active=False).count()

    def _row(p):
        return {
            'id': p.id, 'slug': p.slug, 'lc_id': p.lc_id, 'title': p.title,
            'difficulty': p.difficulty, 'nexlab_topic': p.nexlab_topic,
            'is_active': bool(p.is_active), 'acceptance': p.acceptance,
        }
    return jsonify({
        'filter': filt, 'total': total, 'page': page,
        'pages': max(1, -(-total // per_page)),
        'summary': {'no_test_cases': no_tests, 'disabled': disabled,
                    'total': Problem.query.count()},
        'problems': [_row(p) for p in rows],
    }), 200


def _problem_payload_error(data, *, partial=False):
    """Validate admin-authored problem fields and test cases before mutating records."""
    if not isinstance(data, dict):
        return 'Request body must be an object.', {}
    normalized = {}
    required = {'title', 'slug', 'difficulty', 'nexlab_topic', 'description'}
    for field in required:
        if not partial and field not in data:
            return f'{field} is required.', {}
    string_limits = {'title': 300, 'slug': 120, 'difficulty': 10, 'nexlab_topic': 60,
                     'description': 100_000, 'lc_id': 10}
    for field, limit in string_limits.items():
        if field not in data:
            continue
        value = data[field]
        if field == 'lc_id' and value is None:
            normalized[field] = None
            continue
        if not isinstance(value, str) or len(value) > limit:
            return f'{field} must be text up to {limit} characters.', {}
        value = value.strip()
        if field in required and not value:
            return f'{field} cannot be empty.', {}
        normalized[field] = value
    if 'slug' in normalized:
        import re
        if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', normalized['slug']):
            return 'slug must contain lowercase letters, numbers, and single hyphens.', {}
    if 'difficulty' in normalized:
        difficulty = normalized['difficulty'].lower()
        if difficulty not in {'easy', 'medium', 'hard'}:
            return 'difficulty must be Easy, Medium, or Hard.', {}
        normalized['difficulty'] = difficulty.capitalize()
    for field in ('topics', 'constraints', 'hints'):
        if field not in data:
            continue
        value = data[field]
        if not isinstance(value, list) or len(value) > 100 or not all(isinstance(x, str) and len(x) <= 500 for x in value):
            return f'{field} must be an array of short text values.', {}
        normalized[field] = [item.strip() for item in value if item.strip()]
    if 'examples' in data:
        examples = data['examples']
        if not isinstance(examples, list) or len(examples) > 50 or not all(
            isinstance(example, dict) and all(
                key not in example or isinstance(example[key], str)
                for key in ('input', 'output', 'explanation')
            ) for example in examples
        ):
            return 'examples must be an array of input/output/explanation objects.', {}
        normalized['examples'] = examples
    if 'starter_code' in data:
        starter_code = data['starter_code']
        if not isinstance(starter_code, dict) or not all(
            isinstance(language, str) and isinstance(code, str) and len(code) <= 50_000
            for language, code in starter_code.items()
        ):
            return 'starter_code must map language names to code text.', {}
        normalized['starter_code'] = starter_code
    if 'test_cases' in data:
        cases = data['test_cases']
        if not isinstance(cases, list) or len(cases) > 200:
            return 'test_cases must be an array of at most 200 cases.', {}
        normalized_cases = []
        for index, case in enumerate(cases, 1):
            if not isinstance(case, dict):
                return f'Test case {index} must be an object.', {}
            input_data = case.get('input_data', case.get('input'))
            expected = case.get('expected')
            is_sample = case.get('is_sample', case.get('sample', False))
            if not isinstance(input_data, str) or not isinstance(expected, str):
                return f'Test case {index} needs text input and expected output.', {}
            if len(input_data) > 100_000 or len(expected) > 100_000 or not isinstance(is_sample, bool):
                return f'Test case {index} has invalid or oversized content.', {}
            normalized_cases.append({'input_data': input_data, 'expected': expected, 'is_sample': is_sample})
        normalized['test_cases'] = normalized_cases
    if 'is_active' in data:
        if not isinstance(data['is_active'], bool):
            return 'is_active must be a boolean.', {}
        normalized['is_active'] = data['is_active']
    if 'is_daily' in data:
        if not isinstance(data['is_daily'], bool):
            return 'is_daily must be a boolean.', {}
        normalized['is_daily'] = data['is_daily']
    if 'daily_date' in data:
        dd = data['daily_date']
        if dd is None or (isinstance(dd, str) and not dd.strip()):
            normalized['daily_date'] = None
        elif isinstance(dd, str):
            from datetime import date as _date
            try:
                normalized['daily_date'] = _date.fromisoformat(dd.strip())
            except ValueError:
                return 'daily_date must be YYYY-MM-DD.', {}
        else:
            return 'daily_date must be YYYY-MM-DD or null.', {}
    if 'lc_id' not in normalized and 'lc_id' in data:
        if data['lc_id'] is not None:
            return 'lc_id must be text or null.', {}
        normalized['lc_id'] = None
    if not partial and 'is_active' not in normalized:
        normalized['is_active'] = False
    if not partial and 'topics' not in normalized:
        normalized['topics'] = []
    if not partial and 'constraints' not in normalized:
        normalized['constraints'] = []
    if not partial and 'hints' not in normalized:
        normalized['hints'] = []
    if not partial and 'examples' not in normalized:
        normalized['examples'] = []
    if not partial and 'starter_code' not in normalized:
        normalized['starter_code'] = {}
    return None, normalized


@admin_content_bp.route('/content/problems', methods=['POST'])
@require_role('platform_admin')
def create_problem():
    data = request.get_json(silent=True)
    error, values = _problem_payload_error(data)
    if error:
        return jsonify({'error': error}), 400
    if Problem.query.filter_by(slug=values['slug']).first():
        return jsonify({'error': 'A problem with this slug already exists.'}), 409
    cases = values.pop('test_cases', [])
    if values.get('is_active') and not cases:
        return jsonify({'error': 'Add at least one test case before enabling this problem.'}), 400
    problem = Problem(**values, source='custom')
    db.session.add(problem)
    db.session.flush()
    for index, case in enumerate(cases):
        db.session.add(PracticeTestCase(problem_id=problem.id, order_index=index, **case))
    _audit('admin.content.problem_create', f'Created problem {problem.slug!r}', 'problem', problem.id, severity='medium')
    db.session.commit()
    return jsonify({'problem': _admin_problem_detail(problem)}), 201


def _admin_problem_detail(problem):
    result = problem.to_dict(include_description=True)
    result.update({
        'id': problem.id,
        'is_active': bool(problem.is_active),
        'lc_id': problem.lc_id,
        'nexlab_topic': problem.nexlab_topic,
        'test_cases': [case.to_dict() for case in problem.test_cases.order_by(PracticeTestCase.order_index.asc()).all()],
    })
    return result


@admin_content_bp.route('/content/problems/<problem_id>', methods=['GET'])
@require_role('platform_admin')
def get_admin_problem(problem_id):
    problem = Problem.query.get(problem_id)
    if not problem:
        return jsonify({'error': 'Problem not found.'}), 404
    return jsonify({'problem': _admin_problem_detail(problem)}), 200


@admin_content_bp.route('/content/problems/<problem_id>', methods=['PATCH'])
@require_role('platform_admin')
def toggle_problem(problem_id):
    problem = Problem.query.get(problem_id)
    if not problem:
        return jsonify({'error': 'Problem not found.'}), 404
    error, values = _problem_payload_error(request.get_json(silent=True), partial=True)
    if error:
        return jsonify({'error': error}), 400
    slug = values.get('slug')
    if slug and Problem.query.filter(Problem.slug == slug, Problem.id != problem.id).first():
        return jsonify({'error': 'A problem with this slug already exists.'}), 409
    new_cases = values.get('test_cases')
    will_be_active = values.get('is_active', bool(problem.is_active))
    current_case_count = problem.test_cases.count()
    if will_be_active and not (len(new_cases) if new_cases is not None else current_case_count):
        return jsonify({'error': 'Add at least one test case before enabling this problem.'}), 400
    changed = []
    for field in ('title', 'slug', 'lc_id', 'difficulty', 'nexlab_topic', 'description',
                  'topics', 'constraints', 'hints', 'examples', 'starter_code', 'is_active',
                  'is_daily', 'daily_date'):
        if field in values:
            setattr(problem, field, values[field])
            changed.append(field)
    if new_cases is not None:
        problem.test_cases.delete()
        for index, case in enumerate(new_cases):
            db.session.add(PracticeTestCase(problem_id=problem.id, order_index=index, **case))
        changed.append('test_cases')
    _audit('admin.content.problem_update', f'Updated problem {problem.slug!r}: {", ".join(changed) or "no fields"}', 'problem', problem.id, severity='medium')
    db.session.commit()
    return jsonify({'problem': _admin_problem_detail(problem)}), 200


# ── daily challenge schedule ───────────────────────────────────────────────

@admin_content_bp.route('/content/daily-schedule', methods=['GET'])
@require_role('platform_admin')
def list_daily_schedule():
    """List problems scheduled as daily challenges (optional start/end YYYY-MM-DD)."""
    from datetime import date as _date
    q = Problem.query.filter(Problem.is_daily.is_(True), Problem.daily_date.isnot(None))
    start_s = (request.args.get('start') or '').strip()
    end_s = (request.args.get('end') or '').strip()
    if start_s:
        try:
            q = q.filter(Problem.daily_date >= _date.fromisoformat(start_s))
        except ValueError:
            return jsonify({'error': 'start must be YYYY-MM-DD.'}), 400
    if end_s:
        try:
            q = q.filter(Problem.daily_date <= _date.fromisoformat(end_s))
        except ValueError:
            return jsonify({'error': 'end must be YYYY-MM-DD.'}), 400

    page = _bounded_int(request.args.get('page'), 1, 1, 100_000)
    per_page = _bounded_int(request.args.get('per_page'), 31, 1, 100)
    q = q.order_by(Problem.daily_date.asc())
    total = q.count()
    items = q.paginate(page=page, per_page=per_page, error_out=False).items
    return jsonify({
        'total': total,
        'page': page,
        'per_page': per_page,
        'pages': max(1, -(-total // per_page)),
        'schedule': [{
            'date': p.daily_date.isoformat() if p.daily_date else None,
            'problem_id': p.id,
            'slug': p.slug,
            'title': p.title,
            'difficulty': p.difficulty,
            'is_active': bool(p.is_active),
        } for p in items],
    }), 200


@admin_content_bp.route('/content/daily-schedule', methods=['POST'])
@require_role('platform_admin')
def assign_daily_schedule():
    """Assign a problem to a specific daily challenge date."""
    from datetime import date as _date
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400
    raw_date = (data.get('date') or data.get('daily_date') or '').strip()
    problem_ref = (data.get('problem_id') or data.get('slug') or '').strip()
    if not raw_date or not problem_ref:
        return jsonify({'error': 'date and problem_id (or slug) are required.'}), 400
    try:
        target_date = _date.fromisoformat(raw_date)
    except ValueError:
        return jsonify({'error': 'date must be YYYY-MM-DD.'}), 400

    problem = Problem.query.filter(
        db.or_(Problem.id == problem_ref, Problem.slug == problem_ref)
    ).first()
    if not problem:
        return jsonify({'error': 'Problem not found.'}), 404
    if not problem.is_active:
        return jsonify({'error': 'Cannot schedule an inactive problem'}), 400

    # Clear any previous problem assigned to this date
    prev = Problem.query.filter(Problem.daily_date == target_date, Problem.id != problem.id).all()
    for p in prev:
        p.is_daily = False
        p.daily_date = None

    problem.is_daily = True
    problem.daily_date = target_date
    _audit('admin.content.daily_assign',
           f'Assigned {problem.slug!r} as daily challenge for {target_date.isoformat()}',
           'problem', problem.id, severity='low')
    db.session.commit()
    return jsonify({
        'assignment': {
            'date': target_date.isoformat(),
            'problem_id': problem.id,
            'slug': problem.slug,
            'title': problem.title,
            'difficulty': problem.difficulty,
        }
    }), 200


# ── study plans & sections CRUD ────────────────────────────────────────────

@admin_content_bp.route('/content/study-plans', methods=['GET'])
@require_role('platform_admin')
def list_study_plans():
    from app.models.practice import StudyPlan, StudyPlanSection
    page = _bounded_int(request.args.get('page'), 1, 1, 100_000)
    per_page = _bounded_int(request.args.get('per_page'), 50, 1, 100)
    q = StudyPlan.query.order_by(StudyPlan.order_index.asc(), StudyPlan.created_at.asc())
    total = q.count()
    plans = q.paginate(page=page, per_page=per_page, error_out=False).items
    plan_ids = [p.id for p in plans]
    sections_by_plan = {}
    if plan_ids:
        secs = StudyPlanSection.query.filter(StudyPlanSection.plan_id.in_(plan_ids)) \
            .order_by(StudyPlanSection.order_index.asc()).all()
        for s in secs:
            sections_by_plan.setdefault(s.plan_id, []).append(s.to_dict())
    result = []
    for p in plans:
        d = p.to_dict()
        d['is_premium'] = bool(p.is_premium)
        d['order_index'] = p.order_index
        d['sections'] = sections_by_plan.get(p.id, [])
        result.append(d)
    return jsonify({
        'total': total,
        'page': page,
        'per_page': per_page,
        'pages': max(1, -(-total // per_page)),
        'study_plans': result,
    }), 200


@admin_content_bp.route('/content/study-plans', methods=['POST'])
@require_role('platform_admin')
def create_study_plan():
    from app.models.practice import StudyPlan
    from sqlalchemy.exc import IntegrityError
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400
    slug = (data.get('slug') or '').strip().lower()
    title = (data.get('title') or '').strip()
    if not slug or not title:
        return jsonify({'error': 'slug and title are required.'}), 400
    if StudyPlan.query.filter_by(slug=slug).first():
        return jsonify({'error': 'A study plan with this slug already exists.'}), 409

    plan = StudyPlan(
        slug=slug,
        title=title,
        description=(data.get('description') or '').strip() or None,
        icon=(data.get('icon') or '🎯').strip(),
        difficulty_mix=(data.get('difficulty_mix') or 'Mixed').strip(),
        estimated_days=data.get('estimated_days'),
        is_premium=bool(data.get('is_premium', False)),
        badge_id=(data.get('badge_id') or '').strip() or None,
        order_index=_bounded_int(data.get('order_index'), 0, 0, 10_000),
    )
    try:
        db.session.add(plan)
        db.session.flush()
        _audit('admin.content.study_plan_create', f'Created study plan {slug!r}', 'study_plan', plan.id)
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify({'error': 'A study plan with this slug already exists.'}), 409
    d = plan.to_dict()
    d['is_premium'] = bool(plan.is_premium)
    d['order_index'] = plan.order_index
    d['sections'] = []
    return jsonify({'study_plan': d}), 201


@admin_content_bp.route('/content/study-plans/<plan_id>', methods=['PATCH'])
@require_role('platform_admin')
def update_study_plan(plan_id):
    from app.models.practice import StudyPlan
    plan = StudyPlan.query.get(plan_id)
    if not plan:
        return jsonify({'error': 'Study plan not found.'}), 404
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400
    changed = []
    for field in ('title', 'description', 'icon', 'difficulty_mix', 'badge_id'):
        if field in data:
            val = data[field]
            if val is not None and not isinstance(val, str):
                return jsonify({'error': f'{field} must be text or null.'}), 400
            setattr(plan, field, val.strip() if isinstance(val, str) else None)
            changed.append(field)
    if 'estimated_days' in data:
        plan.estimated_days = data['estimated_days']
        changed.append('estimated_days')
    if 'is_premium' in data:
        if not isinstance(data['is_premium'], bool):
            return jsonify({'error': 'is_premium must be a boolean.'}), 400
        plan.is_premium = data['is_premium']
        changed.append('is_premium')
    if 'order_index' in data:
        plan.order_index = _bounded_int(data['order_index'], plan.order_index or 0, 0, 10_000)
        changed.append('order_index')
    if not changed:
        return jsonify({'error': 'Nothing to update.'}), 400
    _audit('admin.content.study_plan_update', f'Updated study plan {plan.slug!r}: {", ".join(changed)}', 'study_plan', plan.id)
    db.session.commit()
    d = plan.to_dict()
    d['is_premium'] = bool(plan.is_premium)
    d['order_index'] = plan.order_index
    return jsonify({'study_plan': d}), 200


@admin_content_bp.route('/content/study-plans/<plan_id>', methods=['DELETE'])
@require_role('platform_admin')
def delete_study_plan(plan_id):
    from app.models.practice import StudyPlan
    plan = StudyPlan.query.get(plan_id)
    if not plan:
        return jsonify({'error': 'Study plan not found.'}), 404
    slug = plan.slug
    db.session.delete(plan)
    _audit('admin.content.study_plan_delete', f'Deleted study plan {slug!r}', 'study_plan', plan_id, severity='high')
    db.session.commit()
    return jsonify({'deleted': True}), 200


def _recalculate_study_plan_total(plan_id):
    from app.models.practice import StudyPlan, StudyPlanSection
    plan = StudyPlan.query.get(plan_id)
    if not plan:
        return
    sections = StudyPlanSection.query.filter_by(plan_id=plan_id).all()
    seen = set()
    for s in sections:
        for pid in (s.problem_ids or []):
            if isinstance(pid, str) and pid.strip():
                seen.add(pid.strip())
    plan.total_problems = len(seen)


@admin_content_bp.route('/content/study-plans/<plan_id>/sections', methods=['POST'])
@require_role('platform_admin')
def add_study_plan_section(plan_id):
    from app.models.practice import StudyPlan, StudyPlanSection
    plan = StudyPlan.query.get(plan_id)
    if not plan:
        return jsonify({'error': 'Study plan not found.'}), 404
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400
    title = (data.get('title') or '').strip()
    if not title:
        return jsonify({'error': 'title is required.'}), 400
    problem_ids = data.get('problem_ids', [])
    if not isinstance(problem_ids, list) or not all(isinstance(x, str) for x in problem_ids):
        return jsonify({'error': 'problem_ids must be an array of problem slugs.'}), 400
    last_order = db.session.query(db.func.max(StudyPlanSection.order_index)).filter_by(plan_id=plan.id).scalar()
    order_index = _bounded_int(data.get('order_index'), (last_order if last_order is not None else -1) + 1, 0, 10_000)

    sec = StudyPlanSection(
        plan_id=plan.id,
        title=title,
        order_index=order_index,
        problem_ids=problem_ids,
    )
    db.session.add(sec)
    db.session.flush()
    _recalculate_study_plan_total(plan.id)
    _audit('admin.content.study_plan_section_add', f'Added section {title!r} to plan {plan.slug!r}', 'study_plan_section', sec.id)
    db.session.commit()
    return jsonify({'section': sec.to_dict()}), 201


@admin_content_bp.route('/content/study-plans/<plan_id>/sections/<section_id>', methods=['DELETE'])
@require_role('platform_admin')
def delete_study_plan_section(plan_id, section_id):
    from app.models.practice import StudyPlanSection
    sec = StudyPlanSection.query.filter_by(id=section_id, plan_id=plan_id).first()
    if not sec:
        return jsonify({'error': 'Study plan section not found.'}), 404
    title = sec.title
    db.session.delete(sec)
    db.session.flush()
    _recalculate_study_plan_total(plan_id)
    _audit('admin.content.study_plan_section_delete', f'Deleted section {title!r} from plan {plan_id}', 'study_plan_section', section_id)
    db.session.commit()
    return jsonify({'deleted': True}), 200


@admin_content_bp.route('/content/study-plans/<plan_id>/sections', methods=['DELETE'])
@require_role('platform_admin')
def delete_study_plan_section_by_param(plan_id):
    data = request.get_json(silent=True) or {}
    section_id = (request.args.get('section_id') or data.get('section_id') or '').strip()
    if not section_id:
        return jsonify({'error': 'section_id is required.'}), 400
    return delete_study_plan_section(plan_id, section_id)


# ── quests CRUD ────────────────────────────────────────────────────────────

@admin_content_bp.route('/content/quests', methods=['GET'])
@require_role('platform_admin')
def list_quests():
    from app.models.certificates import QuestDefinition
    page = _bounded_int(request.args.get('page'), 1, 1, 100_000)
    per_page = _bounded_int(request.args.get('per_page'), 50, 1, 100)
    q = QuestDefinition.query.order_by(QuestDefinition.created_at.desc())
    total = q.count()
    items = q.paginate(page=page, per_page=per_page, error_out=False).items
    return jsonify({
        'total': total, 'page': page, 'per_page': per_page,
        'pages': max(1, -(-total // per_page)),
        'quests': [x.to_dict() for x in items],
    }), 200


@admin_content_bp.route('/content/quests', methods=['POST'])
@require_role('platform_admin')
def create_quest():
    from app.models.certificates import QuestDefinition
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400
    slug = (data.get('slug') or '').strip().lower()
    title = (data.get('title') or '').strip()
    quest_type = (data.get('quest_type') or 'daily').strip().lower()
    if not slug or not title:
        return jsonify({'error': 'slug and title are required.'}), 400
    if quest_type not in {'daily', 'weekly', 'milestone'}:
        return jsonify({'error': 'quest_type must be daily, weekly, or milestone.'}), 400
    if QuestDefinition.query.filter_by(slug=slug).first():
        return jsonify({'error': 'A quest with this slug already exists.'}), 409

    quest = QuestDefinition(
        slug=slug,
        title=title,
        description=(data.get('description') or '').strip() or None,
        quest_type=quest_type,
        target_count=_bounded_int(data.get('target_count'), 1, 1, 100_000),
        xp_reward=_bounded_int(data.get('xp_reward'), 25, 0, 100_000),
        is_active=bool(data.get('is_active', True)),
    )
    db.session.add(quest)
    db.session.flush()
    _audit('admin.content.quest_create', f'Created quest {slug!r}', 'quest', quest.id)
    db.session.commit()
    return jsonify({'quest': quest.to_dict()}), 201


@admin_content_bp.route('/content/quests/<quest_id>', methods=['PATCH'])
@require_role('platform_admin')
def update_quest(quest_id):
    from app.models.certificates import QuestDefinition
    quest = QuestDefinition.query.get(quest_id)
    if not quest:
        return jsonify({'error': 'Quest not found.'}), 404
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400
    changed = []
    if 'title' in data and isinstance(data['title'], str) and data['title'].strip():
        quest.title = data['title'].strip(); changed.append('title')
    if 'description' in data:
        quest.description = (data['description'] or '').strip() or None if isinstance(data['description'], str) else None
        changed.append('description')
    if 'quest_type' in data:
        qt = str(data['quest_type'] or '').strip().lower()
        if qt not in {'daily', 'weekly', 'milestone'}:
            return jsonify({'error': 'quest_type must be daily, weekly, or milestone.'}), 400
        quest.quest_type = qt; changed.append('quest_type')
    if 'target_count' in data:
        quest.target_count = _bounded_int(data['target_count'], quest.target_count, 1, 100_000)
        changed.append('target_count')
    if 'xp_reward' in data:
        quest.xp_reward = _bounded_int(data['xp_reward'], quest.xp_reward, 0, 100_000)
        changed.append('xp_reward')
    if 'is_active' in data and isinstance(data['is_active'], bool):
        quest.is_active = data['is_active']; changed.append('is_active')
    if not changed:
        return jsonify({'error': 'Nothing to update.'}), 400
    _audit('admin.content.quest_update', f'Updated quest {quest.slug!r}: {", ".join(changed)}', 'quest', quest.id)
    db.session.commit()
    return jsonify({'quest': quest.to_dict()}), 200


@admin_content_bp.route('/content/quests/<quest_id>', methods=['DELETE'])
@require_role('platform_admin')
def delete_quest(quest_id):
    from app.models.certificates import QuestDefinition
    quest = QuestDefinition.query.get(quest_id)
    if not quest:
        return jsonify({'error': 'Quest not found.'}), 404
    slug = quest.slug
    db.session.delete(quest)
    _audit('admin.content.quest_delete', f'Deleted quest {slug!r}', 'quest', quest_id)
    db.session.commit()
    return jsonify({'deleted': True}), 200


# ── badges CRUD ────────────────────────────────────────────────────────────

@admin_content_bp.route('/content/badges', methods=['GET'])
@require_role('platform_admin')
def list_badges():
    from app.models.certificates import BadgeDefinition
    page = _bounded_int(request.args.get('page'), 1, 1, 100_000)
    per_page = _bounded_int(request.args.get('per_page'), 50, 1, 100)
    q = BadgeDefinition.query.order_by(BadgeDefinition.created_at.desc())
    total = q.count()
    items = q.paginate(page=page, per_page=per_page, error_out=False).items
    return jsonify({
        'total': total, 'page': page, 'per_page': per_page,
        'pages': max(1, -(-total // per_page)),
        'badges': [x.to_dict() for x in items],
    }), 200


@admin_content_bp.route('/content/badges', methods=['POST'])
@require_role('platform_admin')
def create_badge():
    from app.models.certificates import BadgeDefinition
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400
    slug = (data.get('slug') or '').strip().lower()
    name = (data.get('name') or '').strip()
    if not slug or not name:
        return jsonify({'error': 'slug and name are required.'}), 400
    if BadgeDefinition.query.filter_by(slug=slug).first():
        return jsonify({'error': 'A badge with this slug already exists.'}), 409

    criteria = data.get('criteria')
    criteria_json = json.dumps(criteria) if isinstance(criteria, dict) else (data.get('criteria_json') if isinstance(data.get('criteria_json'), str) else None)
    badge = BadgeDefinition(
        slug=slug,
        name=name,
        description=(data.get('description') or '').strip() or None,
        icon=(data.get('icon') or '🏅').strip(),
        category=(data.get('category') or 'general').strip(),
        criteria_json=criteria_json,
        is_active=bool(data.get('is_active', True)),
    )
    db.session.add(badge)
    db.session.flush()
    _audit('admin.content.badge_create', f'Created badge {slug!r}', 'badge', badge.id)
    db.session.commit()
    return jsonify({'badge': badge.to_dict()}), 201


@admin_content_bp.route('/content/badges/<badge_id>', methods=['PATCH'])
@require_role('platform_admin')
def update_badge(badge_id):
    from app.models.certificates import BadgeDefinition
    badge = BadgeDefinition.query.get(badge_id)
    if not badge:
        return jsonify({'error': 'Badge not found.'}), 404
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400
    changed = []
    for field in ('name', 'description', 'icon', 'category'):
        if field in data:
            val = data[field]
            setattr(badge, field, val.strip() if isinstance(val, str) else None)
            changed.append(field)
    if 'criteria' in data:
        badge.criteria_json = json.dumps(data['criteria']) if isinstance(data['criteria'], dict) else None
        changed.append('criteria')
    if 'is_active' in data and isinstance(data['is_active'], bool):
        badge.is_active = data['is_active']; changed.append('is_active')
    if not changed:
        return jsonify({'error': 'Nothing to update.'}), 400
    _audit('admin.content.badge_update', f'Updated badge {badge.slug!r}: {", ".join(changed)}', 'badge', badge.id)
    db.session.commit()
    return jsonify({'badge': badge.to_dict()}), 200


@admin_content_bp.route('/content/badges/<badge_id>', methods=['DELETE'])
@require_role('platform_admin')
def delete_badge(badge_id):
    from app.models.certificates import BadgeDefinition
    badge = BadgeDefinition.query.get(badge_id)
    if not badge:
        return jsonify({'error': 'Badge not found.'}), 404
    slug = badge.slug
    db.session.delete(badge)
    _audit('admin.content.badge_delete', f'Deleted badge {slug!r}', 'badge', badge_id)
    db.session.commit()
    return jsonify({'deleted': True}), 200


# ── coding contests CRUD ───────────────────────────────────────────────────

def _parse_iso_dt(val):
    if not isinstance(val, str) or not val.strip():
        return None
    from datetime import timezone as _tz
    parsed = datetime.fromisoformat(val.strip().replace('Z', '+00:00'))
    return parsed.astimezone(_tz.utc).replace(tzinfo=None) if parsed.tzinfo else parsed


@admin_content_bp.route('/content/contests', methods=['GET'])
@require_role('platform_admin')
def list_contests():
    from app.models.practice_extras import CodingContest
    page = _bounded_int(request.args.get('page'), 1, 1, 100_000)
    per_page = _bounded_int(request.args.get('per_page'), 25, 1, 100)
    q = CodingContest.query.order_by(CodingContest.starts_at.desc())
    total = q.count()
    items = q.paginate(page=page, per_page=per_page, error_out=False).items
    out = []
    for c in items:
        d = c.to_dict()
        d['problem_ids'] = c.problem_ids or []
        d['status'] = c.status_now()
        out.append(d)
    return jsonify({
        'total': total, 'page': page, 'per_page': per_page,
        'pages': max(1, -(-total // per_page)),
        'contests': out,
    }), 200


@admin_content_bp.route('/content/contests', methods=['POST'])
@require_role('platform_admin')
def create_contest():
    from app.models.practice_extras import CodingContest
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400
    title = (data.get('title') or '').strip()
    if not title:
        return jsonify({'error': 'title is required.'}), 400
    try:
        starts_at = _parse_iso_dt(data.get('starts_at'))
        ends_at = _parse_iso_dt(data.get('ends_at'))
    except ValueError:
        return jsonify({'error': 'starts_at and ends_at must be valid ISO-8601 timestamps.'}), 400
    if not starts_at or not ends_at or ends_at <= starts_at:
        return jsonify({'error': 'starts_at and ends_at are required, and ends_at must be after starts_at.'}), 400
    problem_ids = data.get('problem_ids', [])
    if not isinstance(problem_ids, list) or not all(isinstance(x, str) for x in problem_ids):
        return jsonify({'error': 'problem_ids must be an array of problem IDs or slugs.'}), 400

    contest = CodingContest(
        title=title,
        description=(data.get('description') or '').strip() or None,
        starts_at=starts_at,
        ends_at=ends_at,
        problem_ids=problem_ids,
        created_by=g.user_id,
    )
    db.session.add(contest)
    db.session.flush()
    _audit('admin.content.contest_create', f'Created contest {title!r}', 'contest', contest.id)
    db.session.commit()
    d = contest.to_dict()
    d['problem_ids'] = contest.problem_ids or []
    d['status'] = contest.status_now()
    return jsonify({'contest': d}), 201


@admin_content_bp.route('/content/contests/<contest_id>', methods=['PATCH'])
@require_role('platform_admin')
def update_contest(contest_id):
    from app.models.practice_extras import CodingContest
    contest = CodingContest.query.get(contest_id)
    if not contest:
        return jsonify({'error': 'Contest not found.'}), 404
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400
    changed = []
    if 'title' in data and isinstance(data['title'], str) and data['title'].strip():
        contest.title = data['title'].strip(); changed.append('title')
    if 'description' in data:
        contest.description = (data['description'] or '').strip() or None if isinstance(data['description'], str) else None
        changed.append('description')
    if 'starts_at' in data:
        try:
            dt = _parse_iso_dt(data['starts_at'])
        except ValueError:
            return jsonify({'error': 'starts_at must be a valid ISO-8601 timestamp.'}), 400
        if not dt:
            return jsonify({'error': 'starts_at cannot be empty.'}), 400
        contest.starts_at = dt; changed.append('starts_at')
    if 'ends_at' in data:
        try:
            dt = _parse_iso_dt(data['ends_at'])
        except ValueError:
            return jsonify({'error': 'ends_at must be a valid ISO-8601 timestamp.'}), 400
        if not dt:
            return jsonify({'error': 'ends_at cannot be empty.'}), 400
        contest.ends_at = dt; changed.append('ends_at')
    if contest.ends_at <= contest.starts_at:
        return jsonify({'error': 'ends_at must be after starts_at.'}), 400
    if 'problem_ids' in data:
        if not isinstance(data['problem_ids'], list) or not all(isinstance(x, str) for x in data['problem_ids']):
            return jsonify({'error': 'problem_ids must be an array of strings.'}), 400
        contest.problem_ids = data['problem_ids']; changed.append('problem_ids')
    if not changed:
        return jsonify({'error': 'Nothing to update.'}), 400
    _audit('admin.content.contest_update', f'Updated contest {contest.title!r}: {", ".join(changed)}', 'contest', contest.id)
    db.session.commit()
    d = contest.to_dict()
    d['problem_ids'] = contest.problem_ids or []
    d['status'] = contest.status_now()
    return jsonify({'contest': d}), 200


@admin_content_bp.route('/content/contests/<contest_id>', methods=['DELETE'])
@require_role('platform_admin')
def delete_contest(contest_id):
    from app.models.practice_extras import CodingContest
    contest = CodingContest.query.get(contest_id)
    if not contest:
        return jsonify({'error': 'Contest not found.'}), 404
    title = contest.title
    db.session.delete(contest)
    _audit('admin.content.contest_delete', f'Deleted contest {title!r}', 'contest', contest_id, severity='high')
    db.session.commit()
    return jsonify({'deleted': True}), 200
