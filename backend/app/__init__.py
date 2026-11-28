import os
import time
import uuid
import warnings
from flask import Flask, request, g
from dotenv import load_dotenv

# Suppress eventlet deprecation noise
warnings.filterwarnings('ignore', category=DeprecationWarning, module='eventlet')

load_dotenv()

from app.config import config
from app.extensions import db, migrate, jwt, cors, socketio, limiter


def create_app(config_name=None):
    if config_name is None:
        config_name = os.environ.get('FLASK_ENV', 'development')

    app = Flask(__name__, template_folder='../templates')
    app.config.from_object(config[config_name])

    # ── Initialize extensions ─────────────────────────────────────────────
    db.init_app(app)

    # PostgreSQL Row-Level Security (RLS) tenant context hooks
    try:
        from app.db_rls import register_rls_hooks
        register_rls_hooks(app, db)
    except Exception:
        pass

    # Analytics caches are invalidated by the writes themselves (see
    # app/analytics/freshness.py) so no read can serve a pre-write number.
    try:
        from app.analytics.freshness import install_hooks, init_http_cache
        install_hooks()
        init_http_cache(app)
    except Exception:  # never block boot on the cache layer
        pass

    # ── High-Performance SQLite Connection Optimization ──────────────────
    with app.app_context():
        try:
            from sqlalchemy import event
            from sqlalchemy.engine import Engine
            import sqlite3

            @event.listens_for(Engine, "connect")
            def set_sqlite_pragma(dbapi_connection, connection_record):
                if isinstance(dbapi_connection, sqlite3.Connection):
                    cursor = dbapi_connection.cursor()
                    cursor.execute("PRAGMA journal_mode = WAL;")
                    cursor.execute("PRAGMA synchronous = NORMAL;")
                    cursor.execute("PRAGMA cache_size = -64000;")  # 64MB RAM page cache
                    cursor.execute("PRAGMA busy_timeout = 5000;")
                    cursor.execute("PRAGMA temp_store = MEMORY;")
                    cursor.execute("PRAGMA foreign_keys = ON;")
                    cursor.close()
        except Exception:
            pass

    try:
        proxy_hops = int(os.environ.get('TRUST_PROXY_COUNT', '0') or '0')
    except (TypeError, ValueError):
        proxy_hops = 0
    if proxy_hops > 0:
        from werkzeug.middleware.proxy_fix import ProxyFix
        app.wsgi_app = ProxyFix(
            app.wsgi_app,
            x_for=proxy_hops,
            x_proto=proxy_hops,
            x_host=proxy_hops,
            x_prefix=proxy_hops,
        )

    migrate.init_app(app, db)
    jwt.init_app(app)
    if config_name == 'production' and not app.testing:
        from app.config import ProductionConfig
        ProductionConfig.validate()
    else:
        _jsk = app.config.get('JWT_SECRET_KEY') or ''
        if len(_jsk.encode('utf-8')) < 32:
            app.logger.warning(
                'JWT_SECRET_KEY is shorter than 32 bytes (%d bytes); rotate to a >=32-byte random secret.',
                len(_jsk.encode('utf-8')),
            )

    allowed_origins = app.config.get('CORS_ORIGINS', [app.config.get('FRONTEND_URL', 'http://localhost:3000')])
    cors.init_app(app, resources={
        r"/api/*": {
            "origins": allowed_origins,
            "allow_headers": ["Content-Type", "Authorization", "X-Requested-With", "Accept", "X-Request-ID"],
            "expose_headers": ["X-Request-ID"],
            "methods": ["GET", "POST", "PUT", "DELETE", "OPTIONS", "PATCH"],
            "supports_credentials": True,
        }
    })

    @app.before_request
    def start_request_context():
        incoming_rid = (request.headers.get('X-Request-ID') or '').strip()
        if incoming_rid and len(incoming_rid) <= 128 and incoming_rid.isascii() and '\n' not in incoming_rid and '\r' not in incoming_rid:
            g.request_id = incoming_rid
        else:
            g.request_id = uuid.uuid4().hex
        g.req_start_ns = time.perf_counter_ns()

    @app.before_request
    def enforce_json_object_body():
        if request.method in ('POST', 'PUT', 'PATCH', 'DELETE') and request.is_json:
            raw = request.get_data(cache=True)
            if raw and raw.strip():
                parsed = request.get_json(silent=True)
                if not isinstance(parsed, dict):
                    from flask import jsonify
                    return jsonify({'error': 'Request body must be a JSON object.'}), 400

    @app.after_request
    def add_cors_headers(response):
        origin = request.headers.get('Origin')
        if origin and origin in allowed_origins:
            response.headers['Access-Control-Allow-Origin'] = origin
            response.headers['Access-Control-Allow-Credentials'] = 'true'
            response.vary.add('Origin')
            response.headers['Access-Control-Allow-Headers'] = 'Content-Type, Authorization, X-Requested-With, Accept, X-Request-ID'
            response.headers['Access-Control-Expose-Headers'] = 'X-Request-ID'
            response.headers['Access-Control-Allow-Methods'] = 'GET, POST, PUT, DELETE, OPTIONS, PATCH'
        return response

    @app.after_request
    def add_security_and_observability_headers(response):
        rid = getattr(g, 'request_id', None) or uuid.uuid4().hex
        response.headers['X-Request-ID'] = rid
        response.headers.setdefault('X-Content-Type-Options', 'nosniff')
        if request.path.startswith('/lab_records/') or request.path.startswith('/api/uploads/'):
            response.headers.setdefault('X-Frame-Options', 'SAMEORIGIN')
        else:
            response.headers.setdefault('X-Frame-Options', 'DENY')
        response.headers.setdefault('Referrer-Policy', 'strict-origin-when-cross-origin')
        response.headers.setdefault(
            'Permissions-Policy',
            'camera=(self), microphone=(self), display-capture=(self), geolocation=(), payment=(), usb=()'
        )
        if (
            not request.path.startswith('/api/instructor/simulations/')
            and not request.path.startswith('/lab_records/')
            and not request.path.startswith('/api/uploads/')
            and not request.path.startswith('/api/institution/billing/invoices/')
        ):
            response.headers.setdefault(
                'Content-Security-Policy',
                "default-src 'none'; frame-ancestors 'none'",
            )
        else:
            response.headers.setdefault(
                'Content-Security-Policy',
                "default-src 'self' 'unsafe-inline' blob: data:; frame-ancestors 'self'",
            )
        if request.path.startswith('/api/auth/'):
            response.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0'
            response.headers['Pragma'] = 'no-cache'
        is_https = bool(request.is_secure)
        if not app.debug and not app.testing and config_name == 'production' and is_https:
            response.headers.setdefault('Strict-Transport-Security', 'max-age=31536000; includeSubDomains')

        start_ns = getattr(g, 'req_start_ns', None)
        latency_ms = round((time.perf_counter_ns() - start_ns) / 1_000_000, 2) if start_ns is not None else -1.0
        if request.path != '/health' or response.status_code >= 400:
            app.logger.info(
                'http_request method=%s path=%s status=%d latency_ms=%.2f request_id=%s',
                request.method, request.path, response.status_code, latency_ms, rid,
            )
        return response

    # async_mode: 'threading' pairs with waitress (local dev on Windows/Linux);
    # 'eventlet' pairs with `gunicorn -k eventlet` in production. Selected via
    # env so the same code runs on both. When USE_REDIS=true, Socket.IO gets a
    # Redis message-broker so multi-worker fan-out keeps working
    # (single-worker setups don't need it).
    sio_kwargs = {
        'cors_allowed_origins': allowed_origins,
        'async_mode': os.environ.get('SOCKETIO_ASYNC_MODE', 'threading'),
    }
    if app.config.get('USE_REDIS'):
        sio_kwargs['message_queue'] = app.config['REDIS_URL']
    socketio.init_app(app, **sio_kwargs)

    @app.route('/api/uploads/<path:key>', methods=['GET'])
    def serve_local_upload(key):
        from flask import send_from_directory, abort
        from flask_jwt_extended import verify_jwt_in_request, get_jwt
        from app.auth.utils import _is_force_logged_out
        from app.services.storage import UPLOAD_ROOT
        if not key or '\x00' in key:
            abort(400)
        resolved = (UPLOAD_ROOT / key).resolve()
        try:
            inside = os.path.commonpath((str(UPLOAD_ROOT), str(resolved))) == str(UPLOAD_ROOT)
        except ValueError:
            inside = False
        if not inside:
            abort(404)

        norm_key = key.replace('\\', '/').lstrip('/')
        parts = [seg for seg in norm_key.split('/') if seg]
        ext = resolved.suffix.lower().lstrip('.')
        image_exts = {'png', 'jpg', 'jpeg', 'gif', 'webp'}

        # Public image-only prefixes rendered directly via <img> tags
        is_public_image = (
            ext in image_exts and (
                (len(parts) >= 2 and parts[0] in {'logos', 'avatars', 'icons'})
                or (len(parts) >= 4 and parts[0] == 'institutions' and parts[2] == 'subjects')
            )
        )

        if not is_public_image:
            # Fail closed: require valid authenticated JWT for non-public/temp uploads
            try:
                verify_jwt_in_request()
                claims = get_jwt() or {}
            except Exception:
                abort(401)
            if _is_force_logged_out(claims):
                abort(401)
            role = claims.get('role')
            uid = claims.get('sub')
            inst_id = claims.get('institution_id')
            if role != 'platform_admin':
                if parts and parts[0] == 'institutions' and len(parts) >= 2:
                    if inst_id != parts[1]:
                        abort(403)
                elif parts and parts[0] == 'certificates':
                    # Allow certificate owner or same-institution staff
                    allowed_cert = False
                    try:
                        from app.models.certificate import Certificate
                        cert_url = f'/api/uploads/{norm_key}'
                        cert = Certificate.query.filter(
                            Certificate.pdf_url == cert_url
                        ).first()
                        if cert and (
                            cert.user_id == uid
                            or (role in ('institution_admin', 'instructor') and cert.institution_id == inst_id)
                        ):
                            allowed_cert = True
                    except Exception:
                        allowed_cert = False
                    if not allowed_cert:
                        abort(403)
                else:
                    # Unclassified or temporary upload keys are admin-only
                    abort(403)

        if not resolved.is_file():
            abort(404)
        as_attach = ext not in image_exts
        resp = send_from_directory(str(resolved.parent), resolved.name, as_attachment=as_attach)
        resp.headers['X-Content-Type-Options'] = 'nosniff'
        return resp
    limiter.init_app(app)

    # ── Register blueprints ───────────────────────────────────────────────
    from app.auth.routes import auth_bp
    from app.admin.routes import admin_bp, support_portal_bp, help_bp
    from app.admin.incidents import admin_incidents_bp
    from app.admin.certificates import admin_certs_bp, public_certs_bp
    from app.admin.ai_providers import admin_ai_providers_bp
    from app.admin.platform import platform_bp
    from app.institution.routes import institution_bp
    from app.institution.extended import institution_ext_bp
    from app.institution.departments import departments_bp
    from app.institution.planner import planner_bp
    from app.institution.announcements import announcements_inst_bp
    from app.instructor.routes import instructor_bp
    from app.instructor.content import content_bp
    from app.instructor.simulation import simulation_bp
    from app.instructor.attendance import attendance_bp
    from app.instructor.analytics import analytics_bp
    from app.instructor.conductor import conductor_bp
    from app.instructor.features import features_bp
    from app.instructor.management import mgmt_bp
    from app.instructor.tier2 import tier2_bp
    from app.instructor.exams import exam_bp
    from app.student.routes import student_bp
    from app.student.exams import student_exam_bp
    from app.execution.routes import execution_bp
    from app.ai.routes import ai_bp
    from app.ml.routes import ml_bp
    from app.platform_user.routes import platform_user_bp
    from app.practice.routes import practice_bp
    from app.practice.extras import extra_bp
    from app.notifications import notif_bp
    from app.analytics.routes import student_analytics_bp
    from app.student_analytics.routes import student_facing_analytics_bp, platform_public_bp
    from app.platform_user_analytics.routes import platform_user_analytics_bp
    from app.admin.users import admin_users_bp
    from app.admin.tenant import admin_tenant_bp
    from app.admin.content import admin_content_bp
    from app.admin.growth import admin_growth_bp
    from app.admin.metrics import admin_metrics_bp
    from app.admin.governance import admin_governance_bp
    from app.ai.tutor_routes import tutor_bp

    app.register_blueprint(auth_bp,               url_prefix='/api/auth')
    app.register_blueprint(admin_bp,              url_prefix='/api/admin')
    app.register_blueprint(admin_ai_providers_bp, url_prefix='/api/admin')
    app.register_blueprint(admin_users_bp,         url_prefix='/api/admin')
    app.register_blueprint(admin_tenant_bp,        url_prefix='/api/admin')
    app.register_blueprint(admin_content_bp,      url_prefix='/api/admin')
    app.register_blueprint(admin_growth_bp,       url_prefix='/api/admin')
    app.register_blueprint(admin_metrics_bp,      url_prefix='/api/admin')
    app.register_blueprint(admin_governance_bp,   url_prefix='/api/admin')
    app.register_blueprint(admin_incidents_bp)
    app.register_blueprint(admin_certs_bp)
    app.register_blueprint(public_certs_bp)
    app.register_blueprint(support_portal_bp)
    app.register_blueprint(help_bp)
    app.register_blueprint(tutor_bp,             url_prefix='/api/ai')
    app.register_blueprint(platform_bp,           url_prefix='/api/platform')
    app.register_blueprint(platform_public_bp,    url_prefix='/api/platform')
    app.register_blueprint(announcements_inst_bp, url_prefix='/api/institution')
    app.register_blueprint(institution_bp,        url_prefix='/api/institution')
    app.register_blueprint(institution_ext_bp,    url_prefix='/api/institution')
    app.register_blueprint(departments_bp,        url_prefix='/api/institution')
    app.register_blueprint(planner_bp,            url_prefix='/api/institution')
    app.register_blueprint(instructor_bp,      url_prefix='/api/instructor')
    app.register_blueprint(content_bp,         url_prefix='/api/instructor')
    app.register_blueprint(simulation_bp,      url_prefix='/api/instructor')
    app.register_blueprint(attendance_bp,      url_prefix='/api/instructor')
    app.register_blueprint(analytics_bp,       url_prefix='/api/instructor/analytics')
    app.register_blueprint(conductor_bp,       url_prefix='/api/instructor')
    app.register_blueprint(features_bp,        url_prefix='/api/instructor')
    app.register_blueprint(mgmt_bp,            url_prefix='/api/instructor')
    app.register_blueprint(tier2_bp,           url_prefix='/api/instructor')
    app.register_blueprint(exam_bp,            url_prefix='/api/instructor')
    app.register_blueprint(student_bp,         url_prefix='/api/student')
    app.register_blueprint(student_exam_bp,    url_prefix='/api/student')
    app.register_blueprint(execution_bp,       url_prefix='/api/execution')
    app.register_blueprint(ai_bp,              url_prefix='/api/ai')
    app.register_blueprint(ml_bp,              url_prefix='/api/ml')
    app.register_blueprint(platform_user_bp,            url_prefix='/api/platform-user')
    app.register_blueprint(platform_user_analytics_bp,  url_prefix='/api/platform-user/analytics')
    app.register_blueprint(practice_bp,        url_prefix='/api/practice')
    app.register_blueprint(extra_bp,           url_prefix='/api/practice')
    app.register_blueprint(notif_bp,           url_prefix='/api')
    app.register_blueprint(student_analytics_bp, url_prefix='/api/analytics')
    app.register_blueprint(student_facing_analytics_bp, url_prefix='/api/student/analytics')


    # ── Execution Engine v2 (Docker runner) ─────────────────────────────
    # Registered unconditionally — all routes return 503 when the flag is off.
    from app.exec_engine.routes_v2 import exec_v2_bp
    app.register_blueprint(exec_v2_bp, url_prefix='/api/execution')

    # ── Register Socket.io event handlers ────────────────────────────────
    from app.sockets import events  # noqa — registers handlers on import

    # ── Register background jobs ──────────────────────────────────────────
    from app import jobs
    if not app.testing and os.environ.get('RUN_SCHEDULER', 'true').lower() == 'true':
        jobs.init_app(app)
        jobs.start()

    # ── Execution Engine v2 — admission control + reaper ─────────────────
    # Only started when DOCKER_RUNNER_ENABLED=true (master flag off by default).
    if app.config.get('DOCKER_RUNNER_ENABLED', False) and not app.testing:
        from app.exec_engine import admission, reaper
        admission.init_app(app)
        reaper.init_app(app)

    # ── Seed platform config defaults & ensure hot-path DB indexes + AI Harness schema ──
    with app.app_context():
        try:
            from app.models.institution import PlatformConfig
            PlatformConfig.seed_defaults()
        except Exception:
            pass
        try:
            from app.models.admin_copilot import AIGeneratedDocument
            AIGeneratedDocument.__table__.create(bind=db.engine, checkfirst=True)
        except Exception:
            pass
        try:
            from app.models.feedback import SessionFeedbackReceipt
            SessionFeedbackReceipt.__table__.create(bind=db.engine, checkfirst=True)
        except Exception:
            pass
        try:
            from app.models.billing import PlanChangeRequest
            PlanChangeRequest.__table__.create(bind=db.engine, checkfirst=True)
        except Exception:
            pass
        try:
            from app.models.platform_ops import PlatformIncident
            PlatformIncident.__table__.create(bind=db.engine, checkfirst=True)
        except Exception:
            pass
        try:
            from sqlalchemy import text as _sa_text
            _SCHEMA_AND_INDEX_DDL = [
                # AI Harness Phase 1 & 2 schema upgrades (safe idempotent column additions)
                "ALTER TABLE admin_chat_sessions ADD COLUMN role_scope VARCHAR(30) DEFAULT 'institution_admin'",
                "ALTER TABLE admin_chat_sessions ADD COLUMN compact_memory TEXT",
                "ALTER TABLE admin_chat_sessions ADD COLUMN page_context JSON",
                "ALTER TABLE admin_chat_messages ADD COLUMN generated_doc JSON",
                "ALTER TABLE admin_chat_messages ADD COLUMN socratic_filtered BOOLEAN DEFAULT FALSE",
                "ALTER TABLE institution_documents ADD COLUMN scope_type VARCHAR(30) DEFAULT 'institution'",
                "ALTER TABLE institution_documents ADD COLUMN scope_id VARCHAR(36)",
                "ALTER TABLE institution_documents ADD COLUMN doc_type VARCHAR(20) DEFAULT 'pdf'",
                "ALTER TABLE batches ADD COLUMN department_id VARCHAR(36) REFERENCES departments(id)",
                "CREATE INDEX IF NOT EXISTS ix_batches_department_id ON batches (department_id)",
                "ALTER TABLE session_attendance ADD COLUMN feedback_submitted BOOLEAN DEFAULT FALSE",
                # Hot-path indexes
                "CREATE INDEX IF NOT EXISTS ix_grades_student_exp ON grades (student_id, experiment_id)",
                "CREATE INDEX IF NOT EXISTS ix_grades_exp_final ON grades (experiment_id, final_grade)",
                "CREATE INDEX IF NOT EXISTS ix_grades_student_created ON grades (student_id, created_at)",
                "CREATE INDEX IF NOT EXISTS ix_code_attempts_student_exp_sub ON code_attempts (student_id, experiment_id, submitted_at)",
                "CREATE INDEX IF NOT EXISTS ix_code_attempts_student_sub ON code_attempts (student_id, submitted_at)",
                "CREATE INDEX IF NOT EXISTS ix_code_versions_student_exp_ver ON code_versions (student_id, experiment_id, version_number)",
                "CREATE INDEX IF NOT EXISTS ix_code_versions_session_student ON code_versions (session_id, student_id, saved_at)",
                "CREATE INDEX IF NOT EXISTS ix_session_attendance_student_status ON session_attendance (student_id, status)",
                "CREATE INDEX IF NOT EXISTS ix_concept_mastery_inst_student ON concept_mastery (institution_id, student_id)",
                "CREATE INDEX IF NOT EXISTS ix_concept_mastery_inst_concept ON concept_mastery (institution_id, concept)",
                "CREATE INDEX IF NOT EXISTS ix_notifications_user_unread ON notifications (user_id, is_read, created_at)",
                "CREATE INDEX IF NOT EXISTS ix_section_subjects_inst_instr ON section_subjects (institution_id, instructor_id)",
                "CREATE INDEX IF NOT EXISTS ix_section_subjects_sec_subj ON section_subjects (section_id, subject_id)",
                "CREATE INDEX IF NOT EXISTS ix_subjects_inst_dept ON subjects (institution_id, department_id)",
                "CREATE INDEX IF NOT EXISTS ix_experiments_inst_subj ON experiments (institution_id, subject_id)",
                "CREATE INDEX IF NOT EXISTS ix_experiments_instructor ON experiments (instructor_id)",
                "CREATE INDEX IF NOT EXISTS ix_test_cases_experiment ON test_cases (experiment_id)",
                "CREATE INDEX IF NOT EXISTS ix_content_modules_exp_order ON content_modules (experiment_id, display_order)",
                "CREATE INDEX IF NOT EXISTS ix_quiz_questions_module ON quiz_questions (module_id)",
                "CREATE INDEX IF NOT EXISTS ix_exams_inst_subj ON exams (institution_id, subject_id)",
                "CREATE INDEX IF NOT EXISTS ix_exam_questions_exam ON exam_questions (exam_id, display_order)",
                "CREATE INDEX IF NOT EXISTS ix_exam_questions_exp ON exam_questions (experiment_id, display_order)",
                "CREATE INDEX IF NOT EXISTS ix_exam_attempts_student_exam ON exam_attempts (student_id, exam_id)",
                "CREATE INDEX IF NOT EXISTS ix_exam_attempts_student_exp ON exam_attempts (student_id, experiment_id)",
                "CREATE INDEX IF NOT EXISTS ix_practice_subs_stu_run_status_dt ON practice_submissions (student_id, is_run, status, submitted_at)",
                "ALTER TABLE platform_exercises ADD COLUMN content_blocks JSON",
                "CREATE INDEX IF NOT EXISTS ix_platform_exercises_course_order ON platform_exercises (course_id, order_index)",
                "CREATE INDEX IF NOT EXISTS ix_platform_progress_user_course ON platform_progress (user_id, course_id, status)",
                "CREATE INDEX IF NOT EXISTS ix_admin_chat_sessions_user_role ON admin_chat_sessions (user_id, role_scope)",
                "CREATE INDEX IF NOT EXISTS ix_inst_docs_scope ON institution_documents (scope_type, scope_id)",
                "ALTER TABLE code_attempts ADD COLUMN IF NOT EXISTS weighted_score DOUBLE PRECISION",
                "ALTER TABLE exams ADD COLUMN IF NOT EXISTS is_archived BOOLEAN DEFAULT FALSE",
            "ALTER TABLE announcements ADD COLUMN is_pinned BOOLEAN DEFAULT FALSE",
                "ALTER TABLE exam_attempts ADD COLUMN IF NOT EXISTS question_snapshot JSON",
                "ALTER TABLE environment_profiles ADD COLUMN review_note TEXT",
                "ALTER TABLE environment_profiles ADD COLUMN decided_at TIMESTAMP",
                "ALTER TABLE invoices ADD COLUMN billing_cycle VARCHAR(20) DEFAULT 'monthly'",
                "ALTER TABLE invoices ADD COLUMN due_date TIMESTAMP",
                "ALTER TABLE invoices ADD COLUMN notes TEXT",
                "ALTER TABLE experiments ADD COLUMN prerequisites TEXT",
                "ALTER TABLE experiments ADD COLUMN learning_outcomes TEXT",
                "ALTER TABLE invoices ADD COLUMN issued_by_user_id VARCHAR(36)",
                "ALTER TABLE institutions ADD COLUMN operational_settings TEXT",
                "ALTER TABLE support_tickets ADD COLUMN assigned_to_user_id VARCHAR(36)",
                "ALTER TABLE support_tickets ADD COLUMN resolution_note TEXT",
                "ALTER TABLE support_tickets ADD COLUMN resolved_at TIMESTAMP",
            "ALTER TABLE analytics_config ADD COLUMN pass_threshold DOUBLE PRECISION DEFAULT 50.0",
                "ALTER TABLE institutions ADD COLUMN subscription_status VARCHAR(30) DEFAULT 'active'",
                "ALTER TABLE institutions ADD COLUMN trial_ends_at TIMESTAMP",
                "ALTER TABLE institutions ADD COLUMN current_period_start TIMESTAMP",
                "ALTER TABLE institutions ADD COLUMN current_period_end TIMESTAMP",
                "ALTER TABLE institutions ADD COLUMN scheduled_plan VARCHAR(30)",
                "ALTER TABLE institutions ADD COLUMN parent_institution_id VARCHAR(36)",
                "ALTER TABLE institutions ADD COLUMN custom_limits_json TEXT",
                "ALTER TABLE institutions ADD COLUMN created_at TIMESTAMP",
                "ALTER TABLE support_tickets ALTER COLUMN institution_id DROP NOT NULL",
                "ALTER TABLE support_tickets ADD COLUMN requester_role VARCHAR(30) DEFAULT 'institution_admin'",
                "ALTER TABLE support_tickets ADD COLUMN first_responded_at TIMESTAMP",
                "ALTER TABLE support_tickets ADD COLUMN sla_first_response_due TIMESTAMP",
                "ALTER TABLE support_tickets ADD COLUMN sla_resolution_due TIMESTAMP",
                "ALTER TABLE support_tickets ADD COLUMN sla_breached BOOLEAN DEFAULT FALSE",
                "ALTER TABLE support_tickets ADD COLUMN attachments_json TEXT",
                "ALTER TABLE support_tickets ADD COLUMN context_json TEXT",
                "ALTER TABLE platform_courses ADD COLUMN free_preview_count INTEGER DEFAULT 3",
                "ALTER TABLE invoices ADD COLUMN user_id VARCHAR(36)",
                "ALTER TABLE invoices ADD COLUMN billing_scope VARCHAR(20) DEFAULT 'institution'",
                "ALTER TABLE invoices ADD COLUMN payment_provider VARCHAR(32)",
                "ALTER TABLE invoices ADD COLUMN provider_reference VARCHAR(128)",
                # Track B1: PlanTier compute & resource limits (SQLite & Postgres compatible)
                "ALTER TABLE plan_tiers ADD COLUMN cpu_limit_per_run FLOAT DEFAULT 1.0",
                "ALTER TABLE plan_tiers ADD COLUMN memory_mb_per_run INTEGER DEFAULT 256",
                "ALTER TABLE plan_tiers ADD COLUMN disk_mb_per_run INTEGER DEFAULT 64",
                "ALTER TABLE plan_tiers ADD COLUMN storage_gb_limit FLOAT DEFAULT 5.0",
                "ALTER TABLE plan_tiers ADD COLUMN run_timeout_sec INTEGER DEFAULT 5",
                "ALTER TABLE plan_tiers ADD COLUMN compile_timeout_sec INTEGER DEFAULT 10",
                "ALTER TABLE plan_tiers ADD COLUMN max_concurrent_runs INTEGER DEFAULT 4",
                "ALTER TABLE plan_tiers ADD COLUMN daily_exec_runs_limit INTEGER DEFAULT 500",
                "ALTER TABLE plan_tiers ADD COLUMN pids_limit INTEGER DEFAULT 64",
                "ALTER TABLE plan_tiers ADD COLUMN allow_custom_envs BOOLEAN DEFAULT FALSE",
                # Track B1: EnvironmentProfile hardware & runtime specs
                "ALTER TABLE environment_profiles ADD COLUMN cpu_limit FLOAT DEFAULT 1.0",
                "ALTER TABLE environment_profiles ADD COLUMN memory_mb INTEGER DEFAULT 256",
                "ALTER TABLE environment_profiles ADD COLUMN disk_mb INTEGER DEFAULT 64",
                "ALTER TABLE environment_profiles ADD COLUMN timeout_sec INTEGER DEFAULT 5",
                "ALTER TABLE environment_profiles ADD COLUMN compile_timeout_sec INTEGER DEFAULT 10",
                "ALTER TABLE environment_profiles ADD COLUMN pids_limit INTEGER DEFAULT 64",
                "ALTER TABLE environment_profiles ADD COLUMN allow_network BOOLEAN DEFAULT FALSE",
                "ALTER TABLE environment_profiles ADD COLUMN min_plan_key VARCHAR(50)",
            "ALTER TABLE certificate_templates ADD COLUMN layout_style VARCHAR(40) DEFAULT 'executive_parchment'",
            "ALTER TABLE user_subscriptions ADD COLUMN trial_ends_at TIMESTAMP",
            "ALTER TABLE user_subscriptions ADD COLUMN scheduled_plan VARCHAR(50)",
            "ALTER TABLE user_subscriptions ADD COLUMN billing_notes TEXT",
            "ALTER TABLE user_subscriptions ADD COLUMN custom_limits_json TEXT",
            "CREATE INDEX IF NOT EXISTS ix_practice_subs_prob_status_run_dt ON practice_submissions (problem_id, status, is_run, submitted_at)",
            "ALTER TABLE exams ADD COLUMN grace_seconds INTEGER DEFAULT 15",
            "ALTER TABLE live_page_states ADD COLUMN launched_exam_id VARCHAR(36)",
            "ALTER TABLE email_otps ADD COLUMN receipt_hash VARCHAR(64)",
    "ALTER TABLE exams ADD COLUMN results_released BOOLEAN DEFAULT FALSE",
    "ALTER TABLE exam_attempts ADD COLUMN grading_status VARCHAR(20) DEFAULT 'graded'",
    "ALTER TABLE exam_attempts ADD COLUMN grading_error TEXT",
    "ALTER TABLE grades ADD COLUMN source_attempt_id VARCHAR(36)",
    "ALTER TABLE grades ADD COLUMN overridden_components JSON",
    "ALTER TABLE content_progress ADD COLUMN quiz_started_at TIMESTAMP",
            ]
            for _ddl in _SCHEMA_AND_INDEX_DDL:
                try:
                    with db.engine.begin() as _conn:
                        _conn.execute(_sa_text(_ddl))
                except Exception as _ddl_exc:
                    msg = str(_ddl_exc).lower()
                    if 'already exists' not in msg and 'duplicate column' not in msg:
                        app.logger.warning('[startup-ddl] DDL failed (%s): %s', _ddl[:80], _ddl_exc)
        except Exception as _outer_ddl_exc:
            app.logger.warning('[startup-ddl] schema sync skipped: %s', _outer_ddl_exc)

    # ── Root & Health check routes ─────────────────────────────────────────
    @app.route('/')
    def root():
        return {
            'status': 'online',
            'service': 'NexLab Virtual Lab API',
            'version': '1.0.0',
            'health_check': '/health',
            'api_base': '/api',
            'frontend_url': app.config.get('FRONTEND_URL', 'http://localhost:3000')
        }, 200

    @app.route('/health')
    def health():
        from sqlalchemy import text as _sqla_text, inspect as _sqla_inspect
        _t0 = time.perf_counter_ns()
        try:
            db.session.execute(_sqla_text('SELECT 1'))
            required_tables = {
                'institutions', 'users', 'sections', 'section_students',
                'exams', 'exam_attempts', 'ai_policy', 'ai_usage_log', 'audit_logs',
            }
            existing_tables = set(_sqla_inspect(db.engine).get_table_names())
            missing_tables = sorted(required_tables - existing_tables)
            db_latency_ms = round((time.perf_counter_ns() - _t0) / 1_000_000, 2)
            if missing_tables:
                return {
                    'status': 'degraded',
                    'service': 'virtual-lab-api',
                    'database': 'schema_incomplete',
                    'missing_tables': missing_tables,
                    'db_latency_ms': db_latency_ms,
                    'request_id': getattr(g, 'request_id', None),
                }, 503
            return {
                'status': 'ok',
                'service': 'virtual-lab-api',
                'database': 'ok',
                'db_latency_ms': db_latency_ms,
                'request_id': getattr(g, 'request_id', None),
            }, 200
        except Exception as exc:
            db_latency_ms = round((time.perf_counter_ns() - _t0) / 1_000_000, 2)
            try:
                db.session.rollback()
            except Exception:
                pass
            app.logger.warning('[health] DB connectivity check failed: %s', exc)
            return {
                'status': 'degraded',
                'service': 'virtual-lab-api',
                'database': 'error',
                'db_latency_ms': db_latency_ms,
                'request_id': getattr(g, 'request_id', None),
            }, 503

    # ── Serve workspace (platform courses) as static files ────────────────────
    import os as _os
    @app.route('/workspace/')
    @app.route('/workspace/<path:filename>')
    def serve_workspace(filename='index.html'):
        from flask import send_from_directory
        ws_dir = _os.path.join(_os.path.dirname(_os.path.dirname(__file__)), '..', 'workspace')
        return send_from_directory(_os.path.abspath(ws_dir), filename)

    @app.route('/courses/<slug>')
    @app.route('/courses/<slug>/<path:subpath>')
    def serve_course_frontend(slug, subpath=''):
        from flask import send_from_directory
        ws_dir = _os.path.join(_os.path.dirname(_os.path.dirname(__file__)), '..', 'workspace')
        return send_from_directory(_os.path.abspath(ws_dir), 'course.html')

    # ── Local lab record PDF serving (dev mode — no Cloudinary) ──────────
    @app.route('/lab_records/<path:filename>')
    def serve_lab_record(filename):
        from flask import send_from_directory
        lab_dir = _os.path.join(_os.path.dirname(_os.path.dirname(__file__)), 'lab_records')
        return send_from_directory(lab_dir, filename, mimetype='application/pdf')

    # ── JWT error callbacks (return 401 instead of 422 so client intercepts auth errors) ──
    @jwt.expired_token_loader
    def expired_token_callback(jwt_header, jwt_payload):
        return {'error': 'The token has expired', 'code': 'token_expired'}, 401

    @jwt.invalid_token_loader
    def invalid_token_callback(error):
        return {'error': 'Invalid authorization token', 'code': 'invalid_token'}, 401

    @jwt.unauthorized_loader
    def missing_token_callback(error):
        return {'error': 'Authorization header required', 'code': 'authorization_required'}, 401

    # ── Global error handlers ──────────────────────────────────────────────
    @app.errorhandler(400)
    def bad_request(e):
        return {'error': 'Bad request'}, 400

    @app.errorhandler(404)
    def not_found(e):
        return {'error': 'Not found'}, 404

    @app.errorhandler(405)
    def method_not_allowed(e):
        return {'error': 'Method not allowed'}, 405

    @app.errorhandler(413)
    def payload_too_large(e):
        return {'error': 'Request payload too large'}, 413

    @app.errorhandler(415)
    def unsupported_media_type(e):
        return {'error': 'Content-Type must be application/json'}, 415

    @app.errorhandler(422)
    def unprocessable(e):
        return {'error': 'Unprocessable entity'}, 422

    @app.errorhandler(429)
    def rate_limit_exceeded(e):
        return {'error': 'Too many requests. Please try again later.'}, 429

    @app.errorhandler(500)
    def internal_error(e):
        rid = getattr(g, 'request_id', None)
        app.logger.exception('Unhandled 500 error (request_id=%s): %s', rid, e)
        try:
            db.session.rollback()
        except Exception:
            pass
        try:
            from app.services.incidents import report_incident
            report_incident(
                source='http_500',
                severity='critical',
                title=f'HTTP 500 on {request.method} {request.path}',
                detail=f'{type(e).__name__}: {e}',
                metadata={
                    'request_id': rid,
                    'method': request.method,
                    'path': request.path,
                    'exception': type(e).__name__,
                },
            )
        except Exception:
            pass
        return {'error': 'Internal server error', 'request_id': rid}, 500

    return app
