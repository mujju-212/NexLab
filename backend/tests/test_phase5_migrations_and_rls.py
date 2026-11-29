"""Phase 5 Track 5B tests: Alembic migration chain repair & PostgreSQL RLS."""
import io
import os
import tempfile

import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from flask import Flask
from flask_jwt_extended import JWTManager, create_access_token
from flask_sqlalchemy import SQLAlchemy


BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
MIGRATIONS_DIR = os.path.join(BACKEND_DIR, 'migrations')
ALEMBIC_INI = os.path.join(MIGRATIONS_DIR, 'alembic.ini')


def _make_alembic_config(db_url: str, output_buffer=None) -> Config:
    cfg = Config(ALEMBIC_INI, output_buffer=output_buffer)
    cfg.set_main_option('script_location', MIGRATIONS_DIR)
    cfg.set_main_option('sqlalchemy.url', db_url)
    return cfg


def test_single_alembic_head():
    cfg = _make_alembic_config('sqlite:///:memory:')
    script = ScriptDirectory.from_config(cfg)
    heads = script.get_heads()
    assert len(heads) == 1, f'Expected exactly 1 Alembic head, got {heads}'
    assert heads[0] == 'a3b4c5d6e7f8'


def test_fresh_sqlite_upgrade_head_succeeds():
    with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as tf:
        db_path = tf.name

    try:
        db_url = f'sqlite:///{db_path}'
        engine = sa.create_engine(db_url)
        cfg = _make_alembic_config(db_url)
        script = ScriptDirectory.from_config(cfg)
        revs = list(reversed(list(script.walk_revisions())))

        from alembic.operations import Operations
        from alembic.runtime.migration import MigrationContext
        import alembic.op

        orig_attrs = {}
        added_attrs = set()
        with engine.connect() as conn:
            ctx = MigrationContext.configure(conn)
            op_obj = Operations(ctx)
            try:
                for attr in dir(op_obj):
                    if not attr.startswith('_'):
                        if hasattr(alembic.op, attr):
                            orig_attrs[attr] = getattr(alembic.op, attr)
                        else:
                            added_attrs.add(attr)
                        try:
                            setattr(alembic.op, attr, getattr(op_obj, attr))
                        except Exception:
                            pass
                for rev in revs:
                    rev.module.upgrade()
                    conn.commit()
            finally:
                for attr, val in orig_attrs.items():
                    try:
                        setattr(alembic.op, attr, val)
                    except Exception:
                        pass
                for attr in added_attrs:
                    try:
                        delattr(alembic.op, attr)
                    except Exception:
                        pass

        insp = sa.inspect(engine)
        tables = set(insp.get_table_names())
        required = {
            'personal_courses',
            'personal_course_lessons',
            'personal_course_revisions',
            'audit_logs',
            'exams',
            'ai_policy',
        }
        missing = required - tables
        assert not missing, f'Missing expected tables after fresh upgrade: {sorted(missing)}'

        # Verify creator table column contracts
        pc_cols = {c['name'] for c in insp.get_columns('personal_courses')}
        assert {
            'id', 'creator_user_id', 'title', 'slug', 'description',
            'objectives', 'language', 'visibility', 'status',
            'published_version', 'created_at', 'updated_at',
        }.issubset(pc_cols)

        pcl_cols = {c['name'] for c in insp.get_columns('personal_course_lessons')}
        assert {
            'id', 'course_id', 'order_index', 'title', 'lesson_type',
            'content_markdown', 'starter_code', 'reference_solution',
            'test_cases', 'quiz_questions', 'simulation_path',
            'created_at', 'updated_at',
        }.issubset(pcl_cols)

        pcr_cols = {c['name'] for c in insp.get_columns('personal_course_revisions')}
        assert {
            'id', 'course_id', 'version_number', 'snapshot_json', 'published_at',
        }.issubset(pcr_cols)

        engine.dispose()
    finally:
        if os.path.exists(db_path):
            os.unlink(db_path)


def test_offline_postgres_sql_emits_rls():
    buf = io.StringIO()
    cfg = _make_alembic_config('postgresql://user:pass@localhost:5432/nexlab', output_buffer=buf)
    # Run the offline SQL generation directly using a PostgreSQL mock context
    from alembic.operations import Operations
    from alembic.runtime.environment import EnvironmentContext
    from alembic.script import ScriptDirectory

    script = ScriptDirectory.from_config(cfg)
    revs = [script.get_revision('z2a3b4c5d6e7')]

    def _run_upgrade(rev, context):
        return script._upgrade_revs('z2a3b4c5d6e7', rev)

    with EnvironmentContext(
        cfg,
        script,
        fn=_run_upgrade,
        as_sql=True,
        starting_rev='e1f2a3b4c5d6',
        destination_rev='z2a3b4c5d6e7',
        output_buffer=buf,
    ) as env_ctx:
        env_ctx.configure(
            url='postgresql://user:pass@localhost:5432/nexlab',
            dialect_name='postgresql',
            literal_binds=True,
            output_buffer=buf,
        )
        with env_ctx.begin_transaction():
            env_ctx.run_migrations()

    sql_out = buf.getvalue()
    assert 'ENABLE ROW LEVEL SECURITY' in sql_out
    assert "current_setting('app.institution_id', true)" in sql_out
    assert "current_setting('app.rls_bypass', true)" in sql_out
    assert 'CREATE TABLE personal_courses' in sql_out
    assert 'CREATE TABLE personal_course_lessons' in sql_out
    assert 'CREATE TABLE personal_course_revisions' in sql_out


def test_rls_context_hook_sets_and_resets_per_request():
    from app.db_rls import (
        get_active_rls_context,
        register_rls_hooks,
        reset_rls_tenant_context,
        set_rls_tenant_context,
    )

    test_app = Flask(__name__)
    test_app.config['TESTING'] = True
    test_app.config['JWT_SECRET_KEY'] = 'test-secret-key-at-least-32-bytes-long!'
    test_app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///:memory:'
    test_db = SQLAlchemy(test_app)
    JWTManager(test_app)
    register_rls_hooks(test_app, test_db)

    seen_contexts = {}

    @test_app.route('/probe-rls')
    def probe_rls():
        seen_contexts['last'] = get_active_rls_context()
        return seen_contexts['last'], 200

    with test_app.app_context():
        tenant_token = create_access_token(
            identity='user-1',
            additional_claims={'role': 'student', 'institution_id': 'inst-abc-123'},
        )
        admin_token = create_access_token(
            identity='admin-1',
            additional_claims={'role': 'platform_admin', 'institution_id': None},
        )

    client = test_app.test_client()

    # 1. Tenant-scoped request sets institution_id and bypass=False
    r1 = client.get('/probe-rls', headers={'Authorization': f'Bearer {tenant_token}'})
    assert r1.status_code == 200
    assert r1.get_json() == {'institution_id': 'inst-abc-123', 'bypass': False}
    # After request teardown, context is reset to closed default
    assert get_active_rls_context() == {'institution_id': '', 'bypass': False}

    # 2. Platform admin request sets bypass=True
    r2 = client.get('/probe-rls', headers={'Authorization': f'Bearer {admin_token}'})
    assert r2.status_code == 200
    assert r2.get_json() == {'institution_id': '', 'bypass': True}
    assert get_active_rls_context() == {'institution_id': '', 'bypass': False}

    # 3. Unauthenticated request stays closed
    r3 = client.get('/probe-rls')
    assert r3.status_code == 200
    assert r3.get_json() == {'institution_id': '', 'bypass': False}

    # 4. Direct helper set/reset works outside requests
    set_rls_tenant_context('inst-xyz', bypass=False)
    assert get_active_rls_context() == {'institution_id': 'inst-xyz', 'bypass': False}
    reset_rls_tenant_context()
    assert get_active_rls_context() == {'institution_id': '', 'bypass': False}
