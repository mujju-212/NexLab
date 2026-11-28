import hashlib
import hmac
import uuid
import bcrypt
from datetime import datetime, timedelta
from app.extensions import db

OTP_EXPIRY_MINUTES = 10
OTP_MAX_ATTEMPTS = 5
# How long a verified OTP stays usable to complete the actual registration call
OTP_VERIFIED_GRACE_MINUTES = 20


class EmailOTP(db.Model):
    """
    One-time email verification codes.

    Used ONLY for self-service account creation:
      - purpose='individual_register'  -> POST /auth/register (platform_user)
      - purpose='institution_register' -> POST /auth/register (institution_admin + new Institution)

    NOT used for accounts created by an institution/platform admin
    (POST /institution/users, bulk upload, POST /admin/institutions) —
    those are trusted, admin-initiated creations and skip OTP entirely.
    """
    __tablename__ = 'email_otps'

    id             = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    email          = db.Column(db.Text, nullable=False, index=True)
    purpose        = db.Column(db.String(30), nullable=False)
    code_hash      = db.Column(db.Text, nullable=False)

    attempts       = db.Column(db.Integer, default=0)
    verified       = db.Column(db.Boolean, default=False)
    verified_at    = db.Column(db.DateTime)
    receipt_hash   = db.Column(db.String(64), nullable=True, index=True)

    created_at     = db.Column(db.DateTime, default=datetime.utcnow)
    expires_at     = db.Column(db.DateTime, nullable=False)

    @staticmethod
    def hash_code(code: str) -> str:
        return bcrypt.hashpw(code.encode(), bcrypt.gensalt()).decode()

    @staticmethod
    def hash_receipt(token: str) -> str:
        return hashlib.sha256(token.encode('utf-8')).hexdigest()

    def check_receipt(self, token: str) -> bool:
        if not self.receipt_hash or not isinstance(token, str) or not token.strip():
            return False
        return hmac.compare_digest(self.receipt_hash, self.hash_receipt(token.strip()))

    def check_code(self, code: str) -> bool:
        if not isinstance(code, str) or len(code.encode('utf-8')) > 72:
            return False
        try:
            return bcrypt.checkpw(code.encode('utf-8'), self.code_hash.encode('utf-8'))
        except ValueError:
            return False

    @property
    def is_expired(self) -> bool:
        return datetime.utcnow() > self.expires_at

    @property
    def is_verification_still_fresh(self) -> bool:
        """True if this record was verified recently enough to trust during registration."""
        if not self.verified or not self.verified_at:
            return False
        return datetime.utcnow() <= self.verified_at + timedelta(minutes=OTP_VERIFIED_GRACE_MINUTES)
