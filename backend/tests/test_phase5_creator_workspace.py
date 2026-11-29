"""Phase 5 Track 5D Tests: Independent Learner Creator Workspace."""
import pytest
from flask_jwt_extended import create_access_token

from app import create_app
from app.extensions import db
from app.models.creator import PersonalCourse, PersonalCourseLesson, PersonalCourseRevision
from app.models.user import User


@pytest.fixture()
def app_ctx():
    app = create_app()
    app.config['TESTING'] = True
    with app.app_context():
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()


def _auth_header(user: User):
    token = create_access_token(
        identity=user.id,
        additional_claims={
            'role': user.role,
            'institution_id': user.institution_id,
            'iat_f': 9999999999.0,
        },
    )
    return {'Authorization': f'Bearer {token}'}


def _seed_user(email: str, full_name: str, role: str = 'platform_user') -> User:
    user = User(
        email=email,
        full_name=full_name,
        role=role,
        institution_id=None,
        is_active=True,
        password_hash='hashed-dummy',
    )
    db.session.add(user)
    db.session.flush()
    return user


def test_creator_requires_authentication(app_ctx):
    client = app_ctx.test_client()
    assert client.get('/api/practice/creator/courses').status_code == 401
    assert client.post('/api/practice/creator/courses', json={'title': 'Unauthorized'}).status_code == 401


def test_creator_full_crud_and_private_isolation(app_ctx):
    alice = _seed_user('alice@creator.test', 'Alice Learner')
    bob = _seed_user('bob@creator.test', 'Bob Learner')
    db.session.commit()

    client = app_ctx.test_client()
    alice_h = _auth_header(alice)
    bob_h = _auth_header(bob)

    # Create course (attempting visibility='public' must still be forced private)
    r_create = client.post('/api/practice/creator/courses', headers=alice_h, json={
        'title': 'Python Problem Solving',
        'description': 'My personal study track',
        'objectives': ['Master recursion', 'Practice graphs'],
        'language': 'python',
        'visibility': 'public',
    })
    assert r_create.status_code == 201
    course = r_create.get_json()['course']
    course_id = course['id']
    assert course['visibility'] == 'private'
    assert course['status'] == 'draft'
    assert course['published_version'] == 0
    assert course['slug'] == 'python-problem-solving'

    # Duplicate title for same user gets unique slug
    r_dup = client.post('/api/practice/creator/courses', headers=alice_h, json={
        'title': 'Python Problem Solving',
    })
    assert r_dup.status_code == 201
    dup_course = r_dup.get_json()['course']
    assert dup_course['slug'] == 'python-problem-solving-1'

    # Bob cannot see Alice's course in list or read/edit/delete/publish it
    r_bob_list = client.get('/api/practice/creator/courses', headers=bob_h)
    assert r_bob_list.status_code == 200
    assert r_bob_list.get_json()['courses'] == []

    assert client.get(f'/api/practice/creator/courses/{course_id}', headers=bob_h).status_code in (403, 404)
    assert client.put(f'/api/practice/creator/courses/{course_id}', headers=bob_h, json={'title': 'Hacked'}).status_code in (403, 404)
    assert client.delete(f'/api/practice/creator/courses/{course_id}', headers=bob_h).status_code in (403, 404)
    assert client.post(f'/api/practice/creator/courses/{course_id}/lessons', headers=bob_h, json={'title': 'Bad', 'lesson_type': 'text'}).status_code in (403, 404)
    assert client.post(f'/api/practice/creator/courses/{course_id}/publish', headers=bob_h).status_code in (403, 404)

    # Alice adds, edits, and deletes lessons
    r_lesson = client.post(f'/api/practice/creator/courses/{course_id}/lessons', headers=alice_h, json={
        'title': 'Intro Notes',
        'lesson_type': 'text',
        'content_markdown': '# Welcome\nStart here.',
    })
    assert r_lesson.status_code == 201
    lesson_id = r_lesson.get_json()['lesson']['id']

    r_upd_lesson = client.put(
        f'/api/practice/creator/courses/{course_id}/lessons/{lesson_id}',
        headers=alice_h,
        json={'title': 'Updated Intro', 'order_index': 2},
    )
    assert r_upd_lesson.status_code == 200
    assert r_upd_lesson.get_json()['lesson']['title'] == 'Updated Intro'
    assert r_upd_lesson.get_json()['lesson']['order_index'] == 2

    # Bob cannot modify or delete Alice's lesson
    assert client.put(
        f'/api/practice/creator/courses/{course_id}/lessons/{lesson_id}',
        headers=bob_h,
        json={'title': 'Hijack'},
    ).status_code in (403, 404)
    assert client.delete(
        f'/api/practice/creator/courses/{course_id}/lessons/{lesson_id}',
        headers=bob_h,
    ).status_code in (403, 404)

    # Alice deletes the lesson
    r_del_lesson = client.delete(
        f'/api/practice/creator/courses/{course_id}/lessons/{lesson_id}',
        headers=alice_h,
    )
    assert r_del_lesson.status_code == 200

    # Alice deletes the course and cascades cleanly
    assert client.delete(f'/api/practice/creator/courses/{course_id}', headers=alice_h).status_code == 200
    assert PersonalCourse.query.get(course_id) is None
    assert PersonalCourseLesson.query.filter_by(course_id=course_id).count() == 0


def test_creator_publish_validation_and_immutable_revisions(app_ctx):
    alice = _seed_user('alice.pub@creator.test', 'Alice Publisher')
    db.session.commit()
    client = app_ctx.test_client()
    h = _auth_header(alice)

    r_course = client.post('/api/practice/creator/courses', headers=h, json={
        'title': 'Algorithms Lab',
        'language': 'python',
    })
    assert r_course.status_code == 201
    course_id = r_course.get_json()['course']['id']

    # Empty course fails publish validation
    r_empty = client.post(f'/api/practice/creator/courses/{course_id}/publish', headers=h)
    assert r_empty.status_code == 400
    assert 'empty' in r_empty.get_json()['error'].lower()

    # Code lesson without starter_code or test_cases fails validation
    r_bad_code = client.post(f'/api/practice/creator/courses/{course_id}/lessons', headers=h, json={
        'title': 'Empty Code Lesson',
        'lesson_type': 'code',
    })
    assert r_bad_code.status_code == 201
    bad_code_id = r_bad_code.get_json()['lesson']['id']

    r_fail_code = client.post(f'/api/practice/creator/courses/{course_id}/publish', headers=h)
    assert r_fail_code.status_code == 400
    assert r_fail_code.get_json()['details']

    # Fix code lesson with starter_code + test_cases
    client.put(f'/api/practice/creator/courses/{course_id}/lessons/{bad_code_id}', headers=h, json={
        'starter_code': 'def solve(n):\n    return n * 2\n',
        'test_cases': [{'input': '3', 'expected': '6', 'hidden': False}],
    })

    # Quiz lesson without questions fails validation
    r_bad_quiz = client.post(f'/api/practice/creator/courses/{course_id}/lessons', headers=h, json={
        'title': 'Empty Quiz',
        'lesson_type': 'quiz',
    })
    assert r_bad_quiz.status_code == 201
    bad_quiz_id = r_bad_quiz.get_json()['lesson']['id']

    r_fail_quiz = client.post(f'/api/practice/creator/courses/{course_id}/publish', headers=h)
    assert r_fail_quiz.status_code == 400
    assert any('quiz' in msg.lower() for msg in r_fail_quiz.get_json()['details'])

    # Fix quiz lesson
    client.put(f'/api/practice/creator/courses/{course_id}/lessons/{bad_quiz_id}', headers=h, json={
        'quiz_questions': [
            {
                'question': 'What is O(n) for binary search?',
                'options': ['O(1)', 'O(log n)', 'O(n)'],
                'answer': 1,
                'explanation': 'Halves search space each step.',
            }
        ],
    })

    # Publish v1
    r_v1 = client.post(f'/api/practice/creator/courses/{course_id}/publish', headers=h)
    assert r_v1.status_code == 201
    v1 = r_v1.get_json()['revision']
    assert v1['version_number'] == 1
    assert len(v1['snapshot_json']['lessons']) == 2
    assert r_v1.get_json()['course']['status'] == 'published'
    assert r_v1.get_json()['course']['published_version'] == 1

    # Edit course & add simulation lesson, then publish v2
    client.put(f'/api/practice/creator/courses/{course_id}', headers=h, json={
        'title': 'Algorithms Lab v2',
    })
    client.post(f'/api/practice/creator/courses/{course_id}/lessons', headers=h, json={
        'title': 'Sorting Visualizer',
        'lesson_type': 'simulation',
        'simulation_path': '/simulations/sorting/index.html',
    })

    r_v2 = client.post(f'/api/practice/creator/courses/{course_id}/publish', headers=h)
    assert r_v2.status_code == 201
    v2 = r_v2.get_json()['revision']
    assert v2['version_number'] == 2
    assert len(v2['snapshot_json']['lessons']) == 3
    assert v2['snapshot_json']['title'] == 'Algorithms Lab v2'

    # Confirm v1 snapshot stayed immutable
    v1_db = PersonalCourseRevision.query.filter_by(course_id=course_id, version_number=1).first()
    assert v1_db is not None
    assert v1_db.snapshot_json['title'] == 'Algorithms Lab'
    assert len(v1_db.snapshot_json['lessons']) == 2

    # Course detail returns ordered revisions [v2, v1]
    r_detail = client.get(f'/api/practice/creator/courses/{course_id}', headers=h)
    assert r_detail.status_code == 200
    revs = r_detail.get_json()['course']['revisions']
    assert [r['version_number'] for r in revs] == [2, 1]
    assert r_detail.get_json()['course']['lesson_count'] == 3

    # Cascade delete removes revisions too
    assert client.delete(f'/api/practice/creator/courses/{course_id}', headers=h).status_code == 200
    assert PersonalCourseRevision.query.filter_by(course_id=course_id).count() == 0
