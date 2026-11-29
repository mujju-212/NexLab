import os, sys, bcrypt
from datetime import datetime, timedelta

os.environ["DATABASE_URL"] = "sqlite:///:memory:"
os.environ["DOCKER_RUNNER_ENABLED"] = "false"

from app import create_app, db
from app.models.institution import Institution
from app.models.academic import AcademicYear, Batch, Section, SectionSubject, SectionStudent
from app.models.subject import Subject
from app.models.user import User
from app.models.experiment import Experiment, ContentPage, ContentModule, QuizQuestion, ContentProgress
from app.models.session import LabSession
from app.models.exam import Exam, ExamQuestion, ExamAttempt
from app.models.submission import CodeAttempt
from app.models.grading import Grade
from app.services.content_publish import publish_experiment_content
from app.services.grading_service import sync_student_experiment_grade


def _login(client, email):
    r = client.post('/api/auth/login', json={'email': email, 'password': 'Password@123'})
    assert r.status_code == 200, r.get_json()
    return {'Authorization': f"Bearer {r.get_json()['token']}"}


def _seed_full_dsa_scenario():
    pw = bcrypt.hashpw(b"Password@123", bcrypt.gensalt()).decode()
    now = datetime.utcnow()
    inst = Institution(name="NexLab Test Univ", code="NLTU7", is_active=True)
    db.session.add(inst); db.session.flush()
    ay = AcademicYear(institution_id=inst.id, year_label="2026-27", is_active=True)
    db.session.add(ay); db.session.flush()
    batch = Batch(institution_id=inst.id, year_id=ay.id, name="BTech CSE")
    db.session.add(batch); db.session.flush()
    sec = Section(institution_id=inst.id, batch_id=batch.id, name="CSE-A")
    db.session.add(sec); db.session.flush()
    subj = Subject(institution_id=inst.id, name="Data Structures & Algorithms", code="DSA101", total_marks=100, is_active=True)
    db.session.add(subj); db.session.flush()

    instr = User(institution_id=inst.id, email="instr.m7@test.edu", password_hash=pw, full_name="Prof. M7", role="instructor", is_active=True)
    stu1 = User(institution_id=inst.id, email="stu1.m7@test.edu", password_hash=pw, full_name="Student One", role="student", roll_number="CS01", is_active=True)
    stu2 = User(institution_id=inst.id, email="stu2.m7@test.edu", password_hash=pw, full_name="Student Two", role="student", roll_number="CS02", is_active=True)
    outsider = User(institution_id=inst.id, email="outsider.m7@test.edu", password_hash=pw, full_name="Outsider", role="student", roll_number="CS99", is_active=True)
    db.session.add_all([instr, stu1, stu2, outsider]); db.session.flush()

    ss = SectionSubject(institution_id=inst.id, section_id=sec.id, subject_id=subj.id, instructor_id=instr.id)
    db.session.add(ss)
    db.session.add_all([SectionStudent(section_id=sec.id, student_id=stu1.id), SectionStudent(section_id=sec.id, student_id=stu2.id)])
    db.session.flush()

    # Experiment 1: grade_scale=50, weightage=10 (10% of 100-mark subject), quiz rubric=100% with 2 weighted quiz modules
    exp = Experiment(
        institution_id=inst.id, subject_id=subj.id, instructor_id=instr.id,
        exp_number=1, title="BST Lab", aim="BST operations",
        weightage=10, grade_scale=50,
        rubric_test_cases=0, rubric_lab_report=0, rubric_code_quality=0, rubric_viva=0, rubric_quiz=100,
        is_published=True,
    )
    db.session.add(exp); db.session.flush()

    p1 = ContentPage(experiment_id=exp.id, title="Pre-Lab Reading", display_order=1, is_live=True)
    p2 = ContentPage(experiment_id=exp.id, title="Live Class Exercise (Held Back)", display_order=2, is_live=False)
    db.session.add_all([p1, p2]); db.session.flush()

    qm1 = ContentModule(experiment_id=exp.id, page_id=p1.id, module_type='quiz', title='Quiz A', content_data={'weight': 20}, display_order=1)
    qm2 = ContentModule(experiment_id=exp.id, page_id=p2.id, module_type='quiz', title='Quiz B', content_data={'weight': 80}, display_order=2)
    db.session.add_all([qm1, qm2]); db.session.flush()
    publish_experiment_content(exp)

    sess = LabSession(
        institution_id=inst.id, section_subject_id=ss.id, experiment_id=exp.id,
        title="Weekly DSA Lab 1", status="active", current_mode="working",
        scheduled_at=now - timedelta(minutes=10), duration_minutes=90, started_at=now - timedelta(minutes=10),
    )
    db.session.add(sess); db.session.flush()

    # Future unpublished Timed Exam (weight 0.2 = 20 marks of 100)
    exam = Exam(
        institution_id=inst.id, subject_id=subj.id, created_by=instr.id,
        title="Live DSA Quiz Exam", exam_type="mcq",
        duration_minutes=30, grace_seconds=60, grade_weight=0.2,
        available_from=now + timedelta(days=1), due_at=now + timedelta(days=1, hours=2),
        is_published=False, max_attempts=1, pass_threshold=40, results_released=True,
    )
    db.session.add(exam); db.session.flush()
    eq = ExamQuestion(
        exam_id=exam.id, question_type="mcq", prompt="BST in-order?",
        options=["Sorted", "Random"], correct_answer="Sorted", points=50, display_order=1,
    )
    db.session.add(eq)
    db.session.commit()
    return dict(inst=inst, subj=subj, exp=exp, p1=p1, p2=p2, qm1=qm1, qm2=qm2, sess=sess, exam=exam, eq=eq, stu1=stu1, stu2=stu2)


def test_selective_live_publishing_and_live_exam_launch_and_result():
    app = create_app('testing')
    with app.app_context():
        db.drop_all()
        db.create_all()
        s = _seed_full_dsa_scenario()
        client = app.test_client()
        ih = _login(client, "instr.m7@test.edu")
        sh = _login(client, "stu1.m7@test.edu")
        oh = _login(client, "outsider.m7@test.edu")

        # 1. Outsider student blocked from experiment feedback (P0 security fix)
        rf = client.get(f"/api/student/experiments/{s['exp'].id}/feedback", headers=oh)
        assert rf.status_code == 403

        # 2. Before live launch, student sees only Page 1 (Page 2 held back)
        r_pre1 = client.get(f"/api/student/prelab/{s['exp'].id}", headers=sh)
        assert r_pre1.status_code == 200
        page_ids_before = [p['id'] for p in r_pre1.get_json()['pages']]
        assert s['p1'].id in page_ids_before
        assert s['p2'].id not in page_ids_before

        # 3. Instructor launches held-back Page 2 LIVE in Conductor -> Student sees Page 2 immediately
        rlp = client.post(f"/api/instructor/sessions/{s['sess'].id}/launch-page", headers=ih, json={'page_id': s['p2'].id})
        assert rlp.status_code == 200
        r_pre2 = client.get(f"/api/student/prelab/{s['exp'].id}", headers=sh)
        page_ids_after = [p['id'] for p in r_pre2.get_json()['pages']]
        assert s['p2'].id in page_ids_after

        # 4. Instructor launches Timed Exam LIVE from Conductor -> publishes & opens exam
        rle = client.post(f"/api/instructor/sessions/{s['sess'].id}/launch-exam", headers=ih, json={'exam_id': s['exam'].id})
        assert rle.status_code == 200
        assert rle.get_json()['launched_exam']['exam_id'] == s['exam'].id

        # 5. Student starts, submits, and views exam RESULT (P0 AttributeError fix!)
        rs = client.post(f"/api/student/exams/{s['exam'].id}/start", headers=sh, json={})
        assert rs.status_code in (200, 201), rs.get_json()
        att_id = rs.get_json()['attempt']['id']
        rsub = client.post(
            f"/api/student/exams/{s['exam'].id}/attempt/{att_id}/submit",
            headers=sh,
            json={'answers': {s['eq'].id: 'A'}},
        )
        assert rsub.status_code == 200, rsub.get_json()
        rres = client.get(f"/api/student/exams/{s['exam'].id}/result", headers=sh)
        assert rres.status_code == 200, rres.get_json()
        assert rres.get_json()['score'] == 100.0
        assert rres.get_json()['review'][0]['correct_answer'] in ('0', 'Sorted', 'A')

        # 6. Weighted quiz block rollup -> Experiment (scale 50) -> Subject Total (10 + 20 = 30 pts)
        db.session.add(ContentProgress(student_id=s['stu1'].id, module_id=s['qm1'].id, completed=True, score=50.0))
        db.session.add(ContentProgress(student_id=s['stu1'].id, module_id=s['qm2'].id, completed=True, score=100.0))
        db.session.commit()
        sync_student_experiment_grade(s['stu1'].id, s['exp'].id)
        db.session.commit()
        gr = Grade.query.filter_by(student_id=s['stu1'].id, experiment_id=s['exp'].id).first()
        # Weighted average: (50*20 + 100*80)/100 = 90.0%
        assert abs(gr.quiz_grade - 90.0) < 0.01
        assert abs(gr.final_grade - 90.0) < 0.01

        # Verify Instructor & Student Subject Grade Summary match to the exact decimal
        ig = client.get(f"/api/instructor/subjects/{s['subj'].id}/grade-summary", headers=ih).get_json()
        sg = client.get(f"/api/student/subjects/{s['subj'].id}/grade-summary", headers=sh).get_json()
        stu1_row = next(x for x in ig['students'] if x['student_id'] == s['stu1'].id)
        # 90% of 10 pts (=9.0) + 100% of 20 pts (=20.0) = 29.0 / 30.0
        assert abs(stu1_row['subject_score'] - 29.0) < 0.01
        assert abs(sg['earned_score'] - 29.0) < 0.01
        exp_item = next(i for i in sg['items'] if i['experiment_id'] == s['exp'].id)
        assert abs(exp_item['display_score'] - 45.0) < 0.01  # 90% of grade_scale=50 -> 45.0 / 50

        # 7. Plagiarism check with session_id only + deduplication
        identical_code = "def inorder(root):\n    if not root: return []\n    return inorder(root.left) + [root.val] + inorder(root.right)\nprint(inorder(None))\n"
        db.session.add_all([
            CodeAttempt(student_id=s['stu1'].id, experiment_id=s['exp'].id, session_id=s['sess'].id, attempt_number=1, language='python', files={'main.py': identical_code}, is_final_submission=True, compile_status='success'),
            CodeAttempt(student_id=s['stu2'].id, experiment_id=s['exp'].id, session_id=s['sess'].id, attempt_number=1, language='python', files={'main.py': identical_code}, is_final_submission=True, compile_status='success'),
        ])
        db.session.commit()
        rp1 = client.post('/api/ml/plagiarism-check', headers=ih, json={'session_id': s['sess'].id})
        assert rp1.status_code == 200, rp1.get_json()
        assert rp1.get_json()['count'] == 1
        rp2 = client.post('/api/ml/plagiarism-check', headers=ih, json={'session_id': s['sess'].id})
        assert rp2.status_code == 200
        from app.models.feedback import PlagiarismFlag
        assert PlagiarismFlag.query.filter_by(session_id=s['sess'].id).count() == 1

