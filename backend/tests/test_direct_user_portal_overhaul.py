"""
Regression test suite for the Direct Platform User Portal Overhaul:
1. Course Notes CRUD, Editorials, Discussions + Replies + Upvotes
2. Executive Certificate persistence & /api/certificates/verify/<code> (no synthetic 404 IDs)
3. Analytics formula integrity (enrolled_this_month=0 when inactive, period leaderboard, activity year)
4. Institutional student dual-track participation & separation
"""
import os
import uuid
import pytest

os.environ.setdefault("DOCKER_RUNNER_ENABLED", "false")

from app import create_app
from app.extensions import db
from app.models.user import User
from app.models.institution import Institution
from app.models.platform_content import PlatformCourse, PlatformExercise, PlatformProgress
from app.models.certificates import IssuedCertificate
from flask_jwt_extended import create_access_token


@pytest.fixture
def client():
    app = create_app("testing")
    app.config["TESTING"] = True
    with app.app_context():
        db.create_all()
        with app.test_client() as c:
            yield app, c


def _make_user(role="platform_user", institution_id=None, name="Test Learner"):
    uid = str(uuid.uuid4())
    u = User(
        id=uid,
        email=f"{role}_{uid[:8]}@nexlab.test",
        full_name=name,
        role=role,
        institution_id=institution_id,
        password_hash="not-used-in-token-auth",
        is_active=True,
    )
    db.session.add(u)
    db.session.commit()
    token = create_access_token(identity=u.id, additional_claims={"role": u.role, "institution_id": u.institution_id, "email": u.email})
    return u, {"Authorization": f"Bearer {token}"}


def _make_course_and_exercise():
    cid = str(uuid.uuid4())
    slug = f"course-{cid[:8]}"
    c = PlatformCourse(
        id=cid,
        slug=slug,
        title="Algorithms Mastery",
        description="Core algorithms track",
        difficulty="intermediate",
        language="python",
        tags=["Arrays", "Algorithms"],
        is_published=True,
        order_index=1,
    )
    db.session.add(c)
    ex = PlatformExercise(
        id=str(uuid.uuid4()),
        course_id=cid,
        title="Two Pointer Sum",
        description="Find two numbers summing to target.",
        difficulty="easy",
        hint_text="Sort the array and converge two pointers from both ends.",
        xp_reward=25,
        is_published=True,
        order_index=1,
    )
    db.session.add(ex)
    db.session.commit()
    return c, ex


def test_course_notes_editorials_and_discussions_end_to_end(client):
    app, c = client
    with app.app_context():
        user, headers = _make_user(role="platform_user", name="Alice Direct")
        course, ex = _make_course_and_exercise()

        # 1. Create Note
        r = c.post(
            f"/api/platform-user/courses/{course.id}/notes",
            json={"title": "Two Pointer Trick", "content": "Always move the smaller pointer inward."},
            headers=headers,
        )
        assert r.status_code == 201, r.get_data(as_text=True)
        note_id = r.get_json()["note"]["id"]

        # 2. List Notes
        r = c.get(f"/api/platform-user/courses/{course.id}/notes", headers=headers)
        assert r.status_code == 200
        assert len(r.get_json()["notes"]) == 1
        assert r.get_json()["notes"][0]["title"] == "Two Pointer Trick"

        # 3. Delete Note
        r = c.delete(f"/api/platform-user/courses/{course.id}/notes/{note_id}", headers=headers)
        assert r.status_code == 200
        assert c.get(f"/api/platform-user/courses/{course.id}/notes", headers=headers).get_json()["notes"] == []

        # 4. Editorials
        r = c.get(f"/api/platform-user/courses/{course.id}/editorials")
        assert r.status_code == 200
        eds = r.get_json()["editorials"]
        assert len(eds) == 1
        assert eds[0]["title"] == "Two Pointer Sum"
        assert "two pointers" in eds[0]["approach"].lower()

        # 5. Discussions: Thread + Reply + Upvote
        r = c.post(
            f"/api/platform-user/courses/{course.id}/discussions",
            json={"title": "O(n) time?", "body": "Is sorting O(n log n)?", "tag": "Question"},
            headers=headers,
        )
        assert r.status_code == 201
        tid = r.get_json()["post"]["id"]

        r = c.post(
            f"/api/platform-user/courses/{course.id}/discussions",
            json={"parent_id": tid, "body": "Use a hash map for O(n) unsorted!"},
            headers=headers,
        )
        assert r.status_code == 201

        r = c.post(f"/api/platform-user/courses/{course.id}/discussions/{tid}/upvote", headers=headers)
        assert r.status_code == 200
        assert r.get_json()["upvotes"] == 1

        threads = c.get(f"/api/platform-user/courses/{course.id}/discussions").get_json()["threads"]
        assert len(threads) == 1
        assert threads[0]["upvotes"] == 1
        assert len(threads[0]["replies"]) == 1


def test_real_persisted_certificate_and_zero_hardcoded_course_stats(client):
    app, c = client
    with app.app_context():
        # Fresh inactive user -> enrolled_this_month MUST be 0 (not hardcoded 1 or 2)
        inactive_u, inactive_h = _make_user(role="platform_user", name="Inactive User")
        course, ex = _make_course_and_exercise()

        stats_inactive = c.get("/api/platform-user/analytics/courses", headers=inactive_h).get_json()
        assert stats_inactive["enrolled_this_month"] == 0
        assert stats_inactive["completed_courses"] == 0

        # Active user completes all exercises -> real IssuedCertificate persisted & verifiable!
        active_u, active_h = _make_user(role="platform_user", name="Priya Achiever")
        prog = PlatformProgress(
            id=str(uuid.uuid4()),
            user_id=active_u.id,
            course_id=course.id,
            exercise_id=ex.id,
            status="solved",
            attempts=1,
            best_score=100.0,
            xp_earned=25,
        )
        db.session.add(prog)
        db.session.commit()

        stats_active = c.get("/api/platform-user/analytics/courses", headers=active_h).get_json()
        certs = stats_active["certificates"]
        assert len(certs) == 1
        cert_code = certs[0]["certificate_id"]
        assert cert_code.startswith("NEX-")
        assert certs[0]["verify_url"] == f"/verify/{cert_code}"

        # Public verification endpoint MUST succeed (200) for that exact code
        ver = c.get(f"/api/certificates/verify/{cert_code}")
        assert ver.status_code == 200, ver.get_data(as_text=True)
        ver_data = ver.get_json()
        assert ver_data["valid"] is True
        assert (ver_data.get("recipient_name") or (ver_data.get("certificate") or {}).get("recipient_name")) == "Priya Achiever"

        # Certificate download endpoint returns X-Verify-URL pointing to /verify/<code>
        dl = c.get(f"/api/platform-user/courses/{course.id}/certificate", headers=active_h)
        assert dl.status_code == 200
        assert dl.headers.get("X-Certificate-Code") == cert_code
        assert dl.headers.get("X-Verify-URL") == f"/verify/{cert_code}"


def test_institutional_student_dual_track_and_activity_year(client):
    app, c = client
    with app.app_context():
        inst = Institution(
            id=str(uuid.uuid4()),
            name="Test Engineering College",
            code=f"TEC{uuid.uuid4().hex[:4].upper()}",
        )
        db.session.add(inst)
        db.session.commit()

        student, s_headers = _make_user(role="student", institution_id=inst.id, name="Rohan Student")
        direct, d_headers = _make_user(role="platform_user", institution_id=None, name="Maya Direct")
        course, ex = _make_course_and_exercise()

        # Institutional student can participate in direct platform course progress & analytics
        db.session.add(
            PlatformProgress(
                id=str(uuid.uuid4()),
                user_id=student.id,
                course_id=course.id,
                exercise_id=ex.id,
                status="solved",
                attempts=1,
                best_score=100.0,
                xp_earned=25,
            )
        )
        db.session.commit()

        # Activity endpoint accepts ?year= cleanly
        r_act = c.get("/api/platform-user/analytics/activity?days=365&year=2025", headers=s_headers)
        assert r_act.status_code == 200
        act_data = r_act.get_json()
        assert "max_daily_solves" in act_data["summary"]

        # Platform overview works for both institutional student and direct user
        assert c.get("/api/platform-user/analytics/overview", headers=s_headers).status_code == 200
        assert c.get("/api/platform-user/analytics/overview", headers=d_headers).status_code == 200

        # Period leaderboard (weekly/monthly/90d) executes cleanly
        for per in ("all_time", "monthly", "weekly", "90d"):
            r_lb = c.get(f"/api/platform-user/analytics/leaderboard?scope=global&period={per}", headers=d_headers)
            assert r_lb.status_code == 200, f"period={per} failed"
