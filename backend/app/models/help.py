import uuid
from datetime import datetime
from app.extensions import db


class FAQArticle(db.Model):
    __tablename__ = 'faq_articles'

    id              = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    category        = db.Column(db.String(50), nullable=False, index=True)
    category_title  = db.Column(db.String(100), nullable=False)
    question        = db.Column(db.Text, nullable=False)
    answer          = db.Column(db.Text, nullable=False)
    helpful_count   = db.Column(db.Integer, default=0)
    unhelpful_count = db.Column(db.Integer, default=0)
    is_published    = db.Column(db.Boolean, default=True)
    order           = db.Column(db.Integer, default=0)
    tags            = db.Column(db.Text)  # JSON list of search keywords
    created_at      = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        import json
        tag_list = []
        if self.tags:
            try:
                tag_list = json.loads(self.tags)
            except Exception:
                tag_list = []

        return {
            'id':              self.id,
            'category':        self.category,
            'category_title':  self.category_title,
            'question':        self.question,
            'answer':          self.answer,
            'helpful_count':   self.helpful_count or 0,
            'unhelpful_count': self.unhelpful_count or 0,
            'is_published':    self.is_published,
            'order':           self.order,
            'tags':            tag_list,
            'created_at':      self.created_at.isoformat() if self.created_at else None,
        }


SLA_WINDOWS_HOURS = {
    'urgent': (1, 4),
    'high':   (4, 24),
    'medium': (8, 48),
    'low':    (24, 72),
}


def compute_sla_deadlines(priority: str, created_at=None):
    """Return (first_response_due, resolution_due) UTC datetimes based on priority."""
    from datetime import timedelta
    base = created_at or datetime.utcnow()
    fr_hrs, res_hrs = SLA_WINDOWS_HOURS.get((priority or 'medium').lower(), (8, 48))
    return base + timedelta(hours=fr_hrs), base + timedelta(hours=res_hrs)


ALLOWED_SUPPORT_CATEGORIES = (
    'technical', 'billing', 'academic', 'general',
    'security', 'ai', 'account', 'bug', 'feature_request',
)


class SupportTicket(db.Model):
    __tablename__ = 'support_tickets'

    id                     = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    ticket_number          = db.Column(db.String(50), unique=True, nullable=False, index=True)
    institution_id         = db.Column(db.String(36), db.ForeignKey('institutions.id'), nullable=True, index=True)
    user_id                = db.Column(db.String(36), db.ForeignKey('users.id'), nullable=False, index=True)
    requester_role         = db.Column(db.String(30), default='institution_admin', nullable=False, index=True)
    assigned_to_user_id    = db.Column(db.String(36), db.ForeignKey('users.id'), nullable=True, index=True)
    subject                = db.Column(db.String(255), nullable=False)
    category               = db.Column(db.String(50), default='general', index=True)  # technical | billing | academic | general | security | ai | account | bug | feature_request
    priority               = db.Column(db.String(20), default='medium', index=True)   # low | medium | high | urgent
    message                = db.Column(db.Text, nullable=False)
    status                 = db.Column(db.String(20), default='open', index=True)     # open | in_progress | resolved | closed
    resolution_note        = db.Column(db.Text, nullable=True)
    resolved_at            = db.Column(db.DateTime, nullable=True)
    first_responded_at     = db.Column(db.DateTime, nullable=True)
    sla_first_response_due = db.Column(db.DateTime, nullable=True)
    sla_resolution_due     = db.Column(db.DateTime, nullable=True)
    sla_breached           = db.Column(db.Boolean, default=False, nullable=False, index=True)
    attachments_json       = db.Column(db.Text, nullable=True)
    context_json           = db.Column(db.Text, nullable=True)
    created_at             = db.Column(db.DateTime, default=datetime.utcnow, index=True)
    updated_at             = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, index=True)

    replies = db.relationship(
        'SupportTicketReply',
        backref='ticket',
        lazy='dynamic',
        cascade='all, delete-orphan',
        order_by='SupportTicketReply.created_at.asc()',
    )

    def compute_sla_status(self, now=None) -> str:
        """Compute SLA status: 'on_track' | 'at_risk' | 'breached' | 'met'."""
        from datetime import timedelta
        now = now or datetime.utcnow()
        is_closed = self.status in ('resolved', 'closed')

        if is_closed:
            if self.sla_breached:
                return 'breached'
            if self.sla_resolution_due and self.resolved_at and self.resolved_at > self.sla_resolution_due:
                return 'breached'
            if self.sla_first_response_due and self.first_responded_at and self.first_responded_at > self.sla_first_response_due:
                return 'breached'
            return 'met'

        if self.sla_breached:
            return 'breached'

        # Check active deadlines
        if not self.first_responded_at and self.sla_first_response_due:
            if now > self.sla_first_response_due:
                return 'breached'
            at_risk_window = timedelta(minutes=60)
            if self.created_at and self.sla_first_response_due > self.created_at:
                total_fr = self.sla_first_response_due - self.created_at
                at_risk_window = min(at_risk_window, total_fr * 0.25)
            if self.sla_first_response_due - now <= at_risk_window:
                return 'at_risk'

        if self.sla_resolution_due:
            if now > self.sla_resolution_due:
                return 'breached'
            if self.sla_resolution_due - now <= timedelta(hours=2):
                return 'at_risk'

        return 'on_track'

    def to_dict(self, include_replies=False, include_internal=False):
        import json
        date_str = self.created_at.strftime('%d %b %Y, %I:%M %p') if self.created_at else ''
        q_replies = self.replies
        if not include_internal:
            q_replies = q_replies.filter_by(is_internal=False)
        reply_count = q_replies.count()
        attachments = []
        if self.attachments_json:
            try:
                parsed = json.loads(self.attachments_json)
                if isinstance(parsed, list):
                    attachments = parsed
            except Exception:
                attachments = []
        context = {}
        if self.context_json:
            try:
                parsed_ctx = json.loads(self.context_json)
                if isinstance(parsed_ctx, dict):
                    context = parsed_ctx
            except Exception:
                context = {}

        data = {
            'id':                     self.id,
            'ticket_number':          self.ticket_number,
            'institution_id':         self.institution_id,
            'user_id':                self.user_id,
            'requester_role':         self.requester_role or 'institution_admin',
            'assigned_to_user_id':    self.assigned_to_user_id,
            'subject':                self.subject,
            'category':               self.category,
            'priority':               self.priority,
            'message':                self.message,
            'status':                 self.status,
            'resolution_note':        self.resolution_note,
            'resolved_at':            self.resolved_at.isoformat() + 'Z' if self.resolved_at else None,
            'first_responded_at':     self.first_responded_at.isoformat() + 'Z' if self.first_responded_at else None,
            'sla_first_response_due': self.sla_first_response_due.isoformat() + 'Z' if self.sla_first_response_due else None,
            'sla_resolution_due':     self.sla_resolution_due.isoformat() + 'Z' if self.sla_resolution_due else None,
            'sla_breached':           bool(self.sla_breached),
            'sla_status':             self.compute_sla_status(),
            'attachments':            attachments,
            'attachments_json':       self.attachments_json,
            'context':                context,
            'context_json':           self.context_json,
            'created_at':             self.created_at.isoformat() + 'Z' if self.created_at else None,
            'updated_at':             self.updated_at.isoformat() + 'Z' if self.updated_at else None,
            'formatted_date':         date_str,
            'reply_count':            reply_count,
        }
        if include_replies:
            data['replies'] = [r.to_dict() for r in q_replies.all()]
        return data


class SupportTicketReply(db.Model):
    __tablename__ = 'support_ticket_replies'

    id          = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    ticket_id   = db.Column(db.String(36), db.ForeignKey('support_tickets.id', ondelete='CASCADE'), nullable=False, index=True)
    sender_id   = db.Column(db.String(36), db.ForeignKey('users.id'), nullable=False, index=True)
    sender_role = db.Column(db.String(30), nullable=False)  # institution_admin | platform_admin | instructor | student | platform_user
    sender_name = db.Column(db.String(120), nullable=False)
    body        = db.Column(db.Text, nullable=False)
    is_internal = db.Column(db.Boolean, default=False)
    created_at  = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            'id':             self.id,
            'ticket_id':      self.ticket_id,
            'sender_id':      self.sender_id,
            'sender_role':    self.sender_role,
            'sender_name':    self.sender_name,
            'body':           self.body,
            'is_internal':    bool(self.is_internal),
            'created_at':     self.created_at.isoformat() + 'Z' if self.created_at else None,
            'formatted_date': self.created_at.strftime('%d %b %Y, %I:%M %p') if self.created_at else '',
        }


class SupportCannedReply(db.Model):
    __tablename__ = 'support_canned_replies'

    id         = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    title      = db.Column(db.String(160), nullable=False)
    category   = db.Column(db.String(50), default='general', index=True)
    body       = db.Column(db.Text, nullable=False)
    shortcut   = db.Column(db.String(40), nullable=True, index=True)
    created_by = db.Column(db.String(36), db.ForeignKey('users.id'), nullable=True)
    is_active  = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def to_dict(self):
        return {
            'id':         self.id,
            'title':      self.title,
            'category':   self.category or 'general',
            'body':       self.body,
            'shortcut':   self.shortcut,
            'created_by': self.created_by,
            'is_active':  bool(self.is_active),
            'created_at': self.created_at.isoformat() + 'Z' if self.created_at else None,
            'updated_at': self.updated_at.isoformat() + 'Z' if self.updated_at else None,
        }
