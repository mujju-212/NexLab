"""
Independent Learner Creator Workspace — Database Models
========================================================
Matches Track 5B Alembic migration verbatim:
  - PersonalCourse (personal_courses)
  - PersonalCourseLesson (personal_course_lessons)
  - PersonalCourseRevision (personal_course_revisions)
"""
import uuid
from datetime import datetime
from app.extensions import db


VALID_LESSON_TYPES = ('text', 'code', 'quiz', 'simulation')
VALID_COURSE_STATUSES = ('draft', 'published')


class PersonalCourse(db.Model):
    """A private course created by an independent learner."""
    __tablename__ = 'personal_courses'
    __table_args__ = (
        db.UniqueConstraint('creator_user_id', 'slug', name='uq_personal_course_user_slug'),
    )

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    creator_user_id = db.Column(
        db.String(36),
        db.ForeignKey('users.id'),
        nullable=False,
        index=True,
    )
    title = db.Column(db.String(200), nullable=False)
    slug = db.Column(db.String(220), nullable=False)
    description = db.Column(db.Text)
    objectives = db.Column(db.JSON, default=list)
    language = db.Column(db.String(40), default='python')
    visibility = db.Column(db.String(20), default='private', nullable=False)
    status = db.Column(db.String(20), default='draft', nullable=False)
    published_version = db.Column(db.Integer, default=0, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    lessons = db.relationship(
        'PersonalCourseLesson',
        backref='course',
        lazy='dynamic',
        cascade='all, delete-orphan',
        order_by='PersonalCourseLesson.order_index.asc(), PersonalCourseLesson.created_at.asc()',
    )
    revisions = db.relationship(
        'PersonalCourseRevision',
        backref='course',
        lazy='dynamic',
        cascade='all, delete-orphan',
        order_by='PersonalCourseRevision.version_number.desc()',
    )

    def to_dict(self, include_lessons=False, include_revisions=False, lesson_count=None):
        count = lesson_count if lesson_count is not None else self.lessons.count()
        data = {
            'id': self.id,
            'creator_user_id': self.creator_user_id,
            'title': self.title,
            'slug': self.slug,
            'description': self.description or '',
            'objectives': self.objectives if isinstance(self.objectives, list) else [],
            'language': self.language or 'python',
            'visibility': 'private',
            'status': self.status,
            'published_version': self.published_version or 0,
            'lesson_count': count,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None,
        }
        if include_lessons:
            ordered = self.lessons.order_by(
                PersonalCourseLesson.order_index.asc(),
                PersonalCourseLesson.created_at.asc(),
            ).all()
            data['lessons'] = [lesson.to_dict() for lesson in ordered]
        if include_revisions:
            revs = self.revisions.order_by(
                PersonalCourseRevision.version_number.desc(),
            ).all()
            data['revisions'] = [rev.to_dict(include_snapshot=False) for rev in revs]
        return data


class PersonalCourseLesson(db.Model):
    """An ordered lesson inside a PersonalCourse."""
    __tablename__ = 'personal_course_lessons'

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    course_id = db.Column(
        db.String(36),
        db.ForeignKey('personal_courses.id', ondelete='CASCADE'),
        nullable=False,
        index=True,
    )
    order_index = db.Column(db.Integer, default=0, nullable=False)
    title = db.Column(db.String(200), nullable=False)
    lesson_type = db.Column(db.String(30), default='code', nullable=False)
    content_markdown = db.Column(db.Text)
    starter_code = db.Column(db.Text)
    reference_solution = db.Column(db.Text)
    test_cases = db.Column(db.JSON, default=list)
    quiz_questions = db.Column(db.JSON, default=list)
    simulation_path = db.Column(db.String(300))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def to_dict(self):
        return {
            'id': self.id,
            'course_id': self.course_id,
            'order_index': self.order_index,
            'title': self.title,
            'lesson_type': self.lesson_type,
            'content_markdown': self.content_markdown or '',
            'starter_code': self.starter_code or '',
            'reference_solution': self.reference_solution or '',
            'test_cases': self.test_cases if isinstance(self.test_cases, list) else [],
            'quiz_questions': self.quiz_questions if isinstance(self.quiz_questions, list) else [],
            'simulation_path': self.simulation_path or '',
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None,
        }


class PersonalCourseRevision(db.Model):
    """Immutable published snapshot revision of a PersonalCourse."""
    __tablename__ = 'personal_course_revisions'
    __table_args__ = (
        db.UniqueConstraint('course_id', 'version_number', name='uq_personal_course_rev_version'),
    )

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    course_id = db.Column(
        db.String(36),
        db.ForeignKey('personal_courses.id', ondelete='CASCADE'),
        nullable=False,
        index=True,
    )
    version_number = db.Column(db.Integer, nullable=False)
    snapshot_json = db.Column(db.JSON, nullable=False)
    published_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    def to_dict(self, include_snapshot=True):
        data = {
            'id': self.id,
            'course_id': self.course_id,
            'version_number': self.version_number,
            'published_at': self.published_at.isoformat() if self.published_at else None,
        }
        if include_snapshot:
            data['snapshot_json'] = self.snapshot_json
        return data
