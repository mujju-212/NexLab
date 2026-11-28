"""phase5_postgres_rls_and_creator_courses

Revision ID: z2a3b4c5d6e7
Revises: e1f2a3b4c5d6
Create Date: 2026-12-25

Phase 5 Track 5B:
1. Create the 3 Independent Learner Creator Workspace tables:
   - personal_courses
   - personal_course_lessons
   - personal_course_revisions
2. On PostgreSQL, enable Row-Level Security (RLS) and install idempotent
   tenant-isolation policies using initPlan subselects:
     (SELECT current_setting('app.rls_bypass', true)) = 'on'
     OR institution_id = (SELECT current_setting('app.institution_id', true))
"""
from alembic import op
import sqlalchemy as sa

revision = 'z2a3b4c5d6e7'
down_revision = 'e1f2a3b4c5d6'
branch_labels = None
depends_on = None


# Core multi-tenant tables verified against backend/app/models/ that carry institution_id.
RLS_TENANT_TABLES = [
    'users',
    'academic_years',
    'batches',
    'departments',
    'sections',
    'section_subjects',
    'subjects',
    'environment_profiles',
    'experiments',
    'lab_sessions',
    'exams',
    'audit_logs',
    'ai_policy',
    'ai_usage_log',
    'ai_agent_run',
    'ai_user_quotas',
    'ai_feature_configs',
    'ai_provider_configs',
    'ai_harness_runs',
    'security_events',
    'compliance_settings',
    'admin_chat_sessions',
    'institution_documents',
    'ai_generated_documents',
    'ai_document_chunks',
    'plagiarism_flags',
    'proctor_events',
    'session_feedback',
    'announcements',
    'scheduled_announcements',
    'interventions',
    'extensions',
    'concept_mastery',
    'student_rankings',
    'reports',
    'instructor_settings',
    'question_bank',
    'teacher_notes',
    'recurring_plans',
    'invoices',
    'payment_methods',
    'plan_change_requests',
    'support_tickets',
    'issued_certificates',
    'analytics_config',
    'rank_snapshots',
    'student_metric_snapshots',
    'institution_daily_kpis',
]


def _policy_name(table):
    return f'tenant_isolation_{table}'


def _is_offline():
    return bool(op.get_context().as_sql)


def _is_postgres():
    return op.get_bind().dialect.name == 'postgresql'


def _create_creator_tables():
    offline = _is_offline()
    existing_tables = set()
    insp = None
    if not offline:
        insp = sa.inspect(op.get_bind())
        existing_tables = set(insp.get_table_names())

    if 'personal_courses' not in existing_tables:
        op.create_table(
            'personal_courses',
            sa.Column('id', sa.String(36), primary_key=True),
            sa.Column('creator_user_id', sa.String(36), sa.ForeignKey('users.id'), nullable=False),
            sa.Column('title', sa.String(200), nullable=False),
            sa.Column('slug', sa.String(220), nullable=False),
            sa.Column('description', sa.Text(), nullable=True),
            sa.Column('objectives', sa.JSON(), nullable=True),
            sa.Column('language', sa.String(40), server_default='python', nullable=True),
            sa.Column('visibility', sa.String(20), server_default='private', nullable=False),
            sa.Column('status', sa.String(20), server_default='draft', nullable=False),
            sa.Column('published_version', sa.Integer(), server_default='0', nullable=False),
            sa.Column('created_at', sa.DateTime(), nullable=True),
            sa.Column('updated_at', sa.DateTime(), nullable=True),
            sa.UniqueConstraint('creator_user_id', 'slug', name='uq_personal_course_user_slug'),
        )
        op.create_index('ix_personal_courses_creator_user_id', 'personal_courses', ['creator_user_id'])
    elif insp is not None:
        idx = {i['name'] for i in insp.get_indexes('personal_courses')}
        if 'ix_personal_courses_creator_user_id' not in idx:
            op.create_index('ix_personal_courses_creator_user_id', 'personal_courses', ['creator_user_id'])

    if 'personal_course_lessons' not in existing_tables:
        op.create_table(
            'personal_course_lessons',
            sa.Column('id', sa.String(36), primary_key=True),
            sa.Column(
                'course_id',
                sa.String(36),
                sa.ForeignKey('personal_courses.id', ondelete='CASCADE'),
                nullable=False,
            ),
            sa.Column('order_index', sa.Integer(), server_default='0', nullable=False),
            sa.Column('title', sa.String(200), nullable=False),
            sa.Column('lesson_type', sa.String(30), server_default='code', nullable=False),
            sa.Column('content_markdown', sa.Text(), nullable=True),
            sa.Column('starter_code', sa.Text(), nullable=True),
            sa.Column('reference_solution', sa.Text(), nullable=True),
            sa.Column('test_cases', sa.JSON(), nullable=True),
            sa.Column('quiz_questions', sa.JSON(), nullable=True),
            sa.Column('simulation_path', sa.String(300), nullable=True),
            sa.Column('created_at', sa.DateTime(), nullable=True),
            sa.Column('updated_at', sa.DateTime(), nullable=True),
        )
        op.create_index('ix_personal_course_lessons_course_id', 'personal_course_lessons', ['course_id'])
    elif insp is not None:
        idx = {i['name'] for i in insp.get_indexes('personal_course_lessons')}
        if 'ix_personal_course_lessons_course_id' not in idx:
            op.create_index('ix_personal_course_lessons_course_id', 'personal_course_lessons', ['course_id'])

    if 'personal_course_revisions' not in existing_tables:
        op.create_table(
            'personal_course_revisions',
            sa.Column('id', sa.String(36), primary_key=True),
            sa.Column(
                'course_id',
                sa.String(36),
                sa.ForeignKey('personal_courses.id', ondelete='CASCADE'),
                nullable=False,
            ),
            sa.Column('version_number', sa.Integer(), nullable=False),
            sa.Column('snapshot_json', sa.JSON(), nullable=False),
            sa.Column('published_at', sa.DateTime(), nullable=False),
            sa.UniqueConstraint('course_id', 'version_number', name='uq_personal_course_rev_version'),
        )
        op.create_index('ix_personal_course_revisions_course_id', 'personal_course_revisions', ['course_id'])
    elif insp is not None:
        idx = {i['name'] for i in insp.get_indexes('personal_course_revisions')}
        if 'ix_personal_course_revisions_course_id' not in idx:
            op.create_index('ix_personal_course_revisions_course_id', 'personal_course_revisions', ['course_id'])


def _enable_postgres_rls():
    if not _is_postgres():
        return

    offline = _is_offline()
    if offline:
        targets = RLS_TENANT_TABLES
    else:
        insp = sa.inspect(op.get_bind())
        tables = set(insp.get_table_names())
        targets = []
        for table in RLS_TENANT_TABLES:
            if table not in tables:
                continue
            cols = {c['name'] for c in insp.get_columns(table)}
            if 'institution_id' in cols:
                targets.append(table)

    expr = (
        "(SELECT current_setting('app.rls_bypass', true)) = 'on' "
        "OR institution_id = (SELECT current_setting('app.institution_id', true))"
    )
    for table in targets:
        pol = _policy_name(table)
        op.execute(f'ALTER TABLE {table} ENABLE ROW LEVEL SECURITY')
        op.execute(f'DROP POLICY IF EXISTS {pol} ON {table}')
        op.execute(
            f'CREATE POLICY {pol} ON {table} '
            f'USING ({expr}) WITH CHECK ({expr})'
        )


def _disable_postgres_rls():
    if not _is_postgres():
        return

    offline = _is_offline()
    if offline:
        targets = RLS_TENANT_TABLES
    else:
        insp = sa.inspect(op.get_bind())
        tables = set(insp.get_table_names())
        targets = [t for t in RLS_TENANT_TABLES if t in tables]

    for table in reversed(targets):
        pol = _policy_name(table)
        op.execute(f'DROP POLICY IF EXISTS {pol} ON {table}')
        op.execute(f'ALTER TABLE {table} DISABLE ROW LEVEL SECURITY')


def upgrade():
    _create_creator_tables()
    _enable_postgres_rls()


def downgrade():
    _disable_postgres_rls()

    offline = _is_offline()
    existing_tables = {'personal_course_revisions', 'personal_course_lessons', 'personal_courses'}
    if not offline:
        existing_tables = set(sa.inspect(op.get_bind()).get_table_names())

    for table in ('personal_course_revisions', 'personal_course_lessons', 'personal_courses'):
        if table in existing_tables:
            op.drop_table(table)
