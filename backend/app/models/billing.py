import json
import uuid
from datetime import datetime
from app.extensions import db


class Invoice(db.Model):
    __tablename__ = 'invoices'

    id                 = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    institution_id     = db.Column(db.String(36), db.ForeignKey('institutions.id'), nullable=True, index=True)
    user_id            = db.Column(db.String(36), db.ForeignKey('users.id'), nullable=True, index=True)
    billing_scope      = db.Column(db.String(20), nullable=False, default='institution')  # institution | individual
    invoice_number     = db.Column(db.String(50), nullable=False, unique=True, index=True)
    amount             = db.Column(db.Numeric(12, 2, asdecimal=False), nullable=False, default=4999.00)
    currency           = db.Column(db.String(10), default='₹')
    plan               = db.Column(db.String(50), default='NexLab Pro')
    billing_cycle      = db.Column(db.String(20), default='monthly')  # monthly | yearly | custom
    billing_date       = db.Column(db.DateTime, default=datetime.utcnow)
    due_date           = db.Column(db.DateTime, nullable=True)
    status             = db.Column(db.String(20), default='paid')  # paid | pending | overdue | failed | void
    paid_at            = db.Column(db.DateTime, nullable=True)
    payment_method     = db.Column(db.String(50), default='Bank Transfer')
    payment_provider   = db.Column(db.String(32), nullable=True)  # manual | razorpay | stripe
    provider_reference = db.Column(db.String(128), nullable=True)
    items_json         = db.Column(db.Text)  # JSON breakdown of line items
    notes              = db.Column(db.Text, nullable=True)
    issued_by_user_id  = db.Column(db.String(36), db.ForeignKey('users.id'), nullable=True)
    created_at         = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        items = []
        if self.items_json:
            try:
                items = json.loads(self.items_json)
            except Exception:
                items = []

        date_str = self.billing_date.strftime('%d %b %Y') if self.billing_date else ''
        due_str = self.due_date.strftime('%d %b %Y') if self.due_date else None
        amt_val = float(self.amount) if self.amount is not None else 0.0
        amt_fmt = f"{self.currency}{int(amt_val):,}" if (self.currency and float(amt_val).is_integer()) else (
            f"{self.currency}{amt_val:,.2f}" if self.currency else f"{amt_val}"
        )
        user_name = None
        user_email = None
        if self.user_id:
            try:
                from app.models.user import User
                u = User.query.get(self.user_id)
                if u:
                    user_name = u.full_name
                    user_email = u.email
            except Exception:
                pass
        return {
            'id':                 self.id,
            'institution_id':     self.institution_id,
            'user_id':            self.user_id,
            'user_name':          user_name,
            'user_email':         user_email,
            'billing_scope':      self.billing_scope or ('individual' if (self.user_id and not self.institution_id) else 'institution'),
            'invoice_number':     self.invoice_number,
            'amount':             amt_val,
            'amount_formatted':   amt_fmt,
            'currency':           self.currency or '₹',
            'plan':               self.plan,
            'billing_cycle':      self.billing_cycle or 'monthly',
            'billing_date':       self.billing_date.isoformat() if self.billing_date else None,
            'date':               date_str,
            'due_date':           self.due_date.isoformat() if self.due_date else None,
            'due_date_formatted': due_str,
            'status':             self.status,
            'paid_at':            self.paid_at.isoformat() if self.paid_at else None,
            'payment_method':     self.payment_method,
            'payment_provider':   self.payment_provider,
            'provider_reference': self.provider_reference,
            'items':              items,
            'notes':              self.notes or '',
            'issued_by_user_id':  self.issued_by_user_id,
            'created_at':         self.created_at.isoformat() if self.created_at else None,
        }


class PaymentMethod(db.Model):
    __tablename__ = 'payment_methods'

    id              = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    institution_id  = db.Column(db.String(36), db.ForeignKey('institutions.id'), nullable=False, index=True)
    card_brand      = db.Column(db.String(30), default='VISA')  # VISA | Mastercard | RuPay | Amex
    last4           = db.Column(db.String(4), nullable=False)   # e.g. "4242"
    exp_month       = db.Column(db.Integer, nullable=False)     # 1-12
    exp_year        = db.Column(db.Integer, nullable=False)     # e.g. 2028
    cardholder_name = db.Column(db.String(100), default='Institution Admin')
    is_default      = db.Column(db.Boolean, default=True)
    created_at      = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        exp_month_str = str(self.exp_month).zfill(2)
        return {
            'id':              self.id,
            'institution_id':  self.institution_id,
            'card_brand':      self.card_brand,
            'brand':           self.card_brand,
            'last4':           self.last4,
            'exp_month':       self.exp_month,
            'exp_year':        self.exp_year,
            'expiry':          f"{exp_month_str}/{self.exp_year}",
            'cardholder_name': self.cardholder_name,
            'is_default':      self.is_default,
            'created_at':      self.created_at.isoformat() if self.created_at else None,
        }


class PlanChangeRequest(db.Model):
    """Formal upgrade / plan-change workflow between Institution Admin and Platform Admin."""
    __tablename__ = 'plan_change_requests'

    id             = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    institution_id = db.Column(db.String(36), db.ForeignKey('institutions.id'), nullable=False, index=True)
    requested_by   = db.Column(db.String(36), db.ForeignKey('users.id'), nullable=True)
    current_plan   = db.Column(db.String(30), nullable=False, default='free')
    requested_plan = db.Column(db.String(30), nullable=False)
    billing_cycle  = db.Column(db.String(20), nullable=False, default='monthly')  # monthly | yearly
    notes          = db.Column(db.Text, nullable=True)
    status         = db.Column(db.String(20), nullable=False, default='pending', index=True)  # pending | approved | rejected | cancelled
    reviewed_by    = db.Column(db.String(36), db.ForeignKey('users.id'), nullable=True)
    review_note    = db.Column(db.Text, nullable=True)
    decided_at     = db.Column(db.DateTime, nullable=True)
    created_at     = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self, institution_name=None, requester_name=None, reviewer_name=None):
        return {
            'id':               self.id,
            'institution_id':   self.institution_id,
            'institution_name': institution_name,
            'requested_by':     self.requested_by,
            'requester_name':   requester_name,
            'current_plan':     self.current_plan,
            'requested_plan':   self.requested_plan,
            'billing_cycle':    self.billing_cycle or 'monthly',
            'notes':            self.notes or '',
            'status':           self.status,
            'reviewed_by':      self.reviewed_by,
            'reviewer_name':    reviewer_name,
            'review_note':      self.review_note or '',
            'decided_at':       self.decided_at.isoformat() if self.decided_at else None,
            'created_at':       self.created_at.isoformat() if self.created_at else None,
        }


class WebhookEvent(db.Model):
    """Idempotency ledger for processed payment gateway webhooks."""
    __tablename__ = 'webhook_events'
    __table_args__ = (
        db.UniqueConstraint('provider', 'event_id', name='uq_webhook_events_provider_event_id'),
    )

    id           = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    provider     = db.Column(db.String(32), nullable=False)
    event_id     = db.Column(db.String(128), nullable=False)
    event_type   = db.Column(db.String(64), nullable=True)
    processed_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
