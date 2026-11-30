"""Batch B regression tests: Redis SocketStateStore, async bulk CSV upload job, and worker execution."""
import io
import time
import uuid
import pytest
from flask_jwt_extended import create_access_token

from app import create_app
from app.extensions import db
from app.models.institution import Institution
from app.models.user import User
from app.sockets.state_store import SocketStateStore


@pytest.fixture
def batch_b_env(tmp_path, monkeypatch):
    db_file = tmp_path / "batch_b.db"
    monkeypatch.setenv("TEST_DATABASE_URL", f"sqlite:///{db_file}")
    monkeypatch.setenv("JWT_SECRET_KEY", "batch-b-test-jwt-secret-key-32bytes!!")
    monkeypatch.setenv("SECRET_KEY", "batch-b-test-flask-secret-key-32bytes!")
    monkeypatch.setenv("DOCKER_RUNNER_ENABLED", "false")
    monkeypatch.setenv("RATELIMIT_ENABLED", "false")
    monkeypatch.setenv("USE_REDIS", "false")

    app = create_app("testing")
    app.config["SQLALCHEMY_DATABASE_URI"] = f"sqlite:///{db_file}"
    app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {}
    app.config["RATELIMIT_ENABLED"] = False

    with app.app_context():
        db.drop_all()
        db.create_all()
        inst = Institution(
            id=str(uuid.uuid4()),
            name="Batch B Univ",
            code=f"BB-{uuid.uuid4().hex[:5].upper()}",
            plan="pro",
            is_active=True,
        )
        db.session.add(inst)
        db.session.flush()
        admin = User(
            id=str(uuid.uuid4()),
            institution_id=inst.id,
            email="admin@batchb.test",
            full_name="Batch B Admin",
            role="institution_admin",
            password_hash="x",
            is_active=True,
        )
        db.session.add(admin)
        db.session.commit()
        token = create_access_token(
            identity=admin.id,
            additional_claims={"role": "institution_admin", "institution_id": inst.id},
        )
        yield {"app": app, "client": app.test_client(), "token": token, "inst_id": inst.id}
        db.session.remove()
        db.drop_all()


def test_socket_state_store_multi_tab_and_screenshots():
    """SocketStateStore tracks multi-tab SIDs, screenshots, heartbeats, and rate limits cleanly."""
    store = SocketStateStore()
    store.register_socket("sid-1", "sess-1", "stu-1", "student", "Alice")
    store.register_socket("sid-2", "sess-1", "stu-1", "student", "Alice")

    meta, has_others = store.unregister_socket("sid-1")
    assert meta == ("sess-1", "stu-1", "student", "Alice")
    assert has_others is True

    meta2, has_others2 = store.unregister_socket("sid-2")
    assert meta2 == ("sess-1", "stu-1", "student", "Alice")
    assert has_others2 is False

    store.set_screenshot("sess-1", "stu-1", {"full_name": "Alice", "frame": "data:image/jpeg;base64,AAA", "timestamp": "t1"})
    assert store.get_screenshot("sess-1", "stu-1")["frame"].endswith("AAA")
    assert len(store.list_session_screenshots("sess-1")) == 1

    store.set_last_heartbeat("sess-1", "stu-1", 1234.5)
    assert store.get_last_heartbeat("sess-1", "stu-1") == 1234.5

    assert store.allow_event("stu-1", "ping", max_calls=2, window_sec=10.0) is True
    assert store.allow_event("stu-1", "ping", max_calls=2, window_sec=10.0) is True
    assert store.allow_event("stu-1", "ping", max_calls=2, window_sec=10.0) is False


def test_async_bulk_csv_upload_and_poll(batch_b_env):
    """POST /api/institution/users/bulk-upload?async=true queues job, returns 202, and completes cleanly."""
    client = batch_b_env["client"]
    headers = {"Authorization": f"Bearer {batch_b_env['token']}"}

    csv_data = "email,full_name,role\nasync_s1@batchb.test,Student One,student\nasync_s2@batchb.test,Student Two,student\n"
    resp = client.post(
        "/api/institution/users/bulk-upload?async=true",
        headers=headers,
        data={"file": (io.BytesIO(csv_data.encode("utf-8")), "users.csv")},
        content_type="multipart/form-data",
    )
    assert resp.status_code == 202
    body = resp.get_json()
    assert body["async"] is True
    job_id = body["job_id"]

    # Wait briefly for background thread to complete
    final_job = None
    for _ in range(30):
        poll = client.get(f"/api/institution/jobs/{job_id}", headers=headers)
        assert poll.status_code == 200
        final_job = poll.get_json()["job"]
        if final_job["status"] in ("completed", "failed"):
            break
        time.sleep(0.1)

    assert final_job is not None
    assert final_job["status"] == "completed"
    assert final_job["result_payload"]["created_count"] == 2
