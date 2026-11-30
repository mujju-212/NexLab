import uuid
from datetime import datetime
from app.extensions import db


class Subject(db.Model):
    __tablename__ = 'subjects'
    __table_args__ = (
        db.Index('ix_subjects_inst_dept', 'institution_id', 'department_id'),
    )
    id              = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    institution_id  = db.Column(db.String(36), db.ForeignKey('institutions.id'), nullable=False)
    name            = db.Column(db.Text, nullable=False)
    code            = db.Column(db.String(20))               # e.g. "CS3401"
    description     = db.Column(db.Text)
    icon            = db.Column(db.Text, default='datastruct')  # preset name OR Cloudinary URL
    color           = db.Column(db.String(30), default='#7c3aed')
    department_id   = db.Column(db.String(36), db.ForeignKey('departments.id'))
    subject_type    = db.Column(db.String(30), default='Theory')  # Theory, Practical, Lab, Elective
    is_active       = db.Column(db.Boolean, default=True)
    env_profile_id  = db.Column(db.String(36), db.ForeignKey('environment_profiles.id'))
    total_marks     = db.Column(db.Integer, default=100)     # sum of all experiment weightages → max marks for the subject
    created_at      = db.Column(db.DateTime, default=datetime.utcnow)

    experiments     = db.relationship('Experiment', backref='subject', lazy='dynamic')

    def to_dict(self):
        dept = self.department if hasattr(self, 'department') and self.department else None
        return {
            'id': self.id,
            'name': self.name,
            'code': self.code or '',
            'description': self.description or '',
            'icon': self.icon or 'datastruct',
            'color': self.color or '#7c3aed',
            'department_id': self.department_id,
            'department_name': dept.name if dept else None,
            'subject_type': self.subject_type or 'Theory',
            'is_active': bool(self.is_active) if self.is_active is not None else True,
            'env_profile_id': self.env_profile_id,
            'total_marks': self.total_marks or 100,
        }


class EnvironmentProfile(db.Model):
    """Docker image profiles — predefined or instructor-requested custom"""
    __tablename__ = 'environment_profiles'
    id                  = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    institution_id      = db.Column(db.String(36), db.ForeignKey('institutions.id'), index=True)
    # NULL institution_id = platform-wide default profile

    name                = db.Column(db.Text, unique=True, nullable=False)  # 'data-science'
    display_name        = db.Column(db.Text, nullable=False)               # 'Data Science (numpy, pandas, sklearn)'
    docker_image        = db.Column(db.Text, nullable=False)               # 'virtuallab/data-science:latest'
    is_platform_default = db.Column(db.Boolean, default=False)
    pip_packages        = db.Column(db.JSON)                               # ["numpy==1.26.4", ...]
    apt_packages        = db.Column(db.JSON)
    build_status        = db.Column(db.String(20), default='active')
    # build_status: pending | building | active | failed

    # Hardware & runtime resource specs
    cpu_limit           = db.Column(db.Float, nullable=False, default=1.0)
    memory_mb           = db.Column(db.Integer, nullable=False, default=256)
    disk_mb             = db.Column(db.Integer, nullable=False, default=64)
    timeout_sec         = db.Column(db.Integer, nullable=False, default=5)
    compile_timeout_sec = db.Column(db.Integer, nullable=False, default=10)
    pids_limit          = db.Column(db.Integer, nullable=False, default=64)
    allow_network       = db.Column(db.Boolean, nullable=False, default=False)
    min_plan_key        = db.Column(db.String(50), nullable=True)

    created_by          = db.Column(db.String(36), db.ForeignKey('users.id'))
    approved_by         = db.Column(db.String(36), db.ForeignKey('users.id'))
    review_note         = db.Column(db.Text, nullable=True)
    decided_at          = db.Column(db.DateTime, nullable=True)
    created_at          = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            'id': self.id,
            'institution_id': self.institution_id,
            'name': self.name,
            'display_name': self.display_name,
            'docker_image': self.docker_image,
            'is_platform_default': bool(self.is_platform_default),
            'pip_packages': self.pip_packages or [],
            'apt_packages': self.apt_packages or [],
            'build_status': self.build_status,
            'cpu_limit': float(self.cpu_limit) if self.cpu_limit is not None else 1.0,
            'memory_mb': int(self.memory_mb) if self.memory_mb is not None else 256,
            'disk_mb': int(self.disk_mb) if self.disk_mb is not None else 64,
            'timeout_sec': int(self.timeout_sec) if self.timeout_sec is not None else 5,
            'compile_timeout_sec': int(self.compile_timeout_sec) if self.compile_timeout_sec is not None else 10,
            'pids_limit': int(self.pids_limit) if self.pids_limit is not None else 64,
            'allow_network': bool(self.allow_network),
            'min_plan_key': self.min_plan_key,
            'created_by': self.created_by,
            'approved_by': self.approved_by,
            'review_note': self.review_note or '',
            'decided_at': self.decided_at.isoformat() if self.decided_at else None,
            'created_at': self.created_at.isoformat() if self.created_at else None,
        }
