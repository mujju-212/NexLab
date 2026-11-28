"""
Universal notifications API — works for every role (student, instructor,
institution_admin, platform_admin, platform_user).

GET    /api/notifications              → {notifications: [...], unread: n, total, page, pages, type_counts}
GET    /api/notifications/unread       → {unread: n}
POST   /api/notifications/read-all     → marks every unread row read
POST   /api/notifications/<id>/read    → marks one read
POST   /api/notifications/<id>/unread  → marks one unread
DELETE /api/notifications/<id>         → deletes one notification
DELETE /api/notifications/clear-read   → clears all read notifications
"""
from datetime import datetime
from flask import Blueprint, jsonify, g, request
from sqlalchemy import func, or_
from app.auth.utils import require_auth
from app.models.feedback import Notification
from app.extensions import db

notif_bp = Blueprint('notifications', __name__)

NOTIF_ICONS = {
    'session_reminder': 'calendar',
    'session_scheduled': 'calendar',
    'session_started': 'radio',
    'session_ended': 'check',
    'grade_published': 'trophy',
    'alert': 'alert',
    'announcement': 'megaphone',
    'catchup_available': 'rotate',
    'billing': 'credit-card',
    'environment': 'cpu',
    'support': 'life-buoy',
    'security': 'shield',
    'incident': 'alert-triangle',
}


def _notification_payload(notif: Notification) -> dict:
    return {
        'id': notif.id,
        'type': notif.type or 'alert',
        'title': notif.title,
        'message': notif.message,
        'is_read': bool(notif.is_read),
        'created_at': notif.created_at.isoformat() + 'Z' if notif.created_at else None,
    }


def _emit_notification(user_id: str, notif: Notification) -> None:
    try:
        from app.extensions import socketio
        payload = _notification_payload(notif)
        room = f'user_{user_id}'
        socketio.emit('notification', payload, room=room)
        socketio.emit('new_notification', payload, room=room)
    except Exception:
        pass


def emit_notifications(notifications) -> None:
    """Safely emit Socket.IO events for a collection of Notification rows or (user_id, Notification) tuples."""
    if not notifications:
        return
    for item in notifications:
        try:
            if isinstance(item, tuple) and len(item) == 2:
                uid, notif = item
            else:
                notif = item
                uid = getattr(notif, 'user_id', None)
            if uid and notif is not None:
                _emit_notification(uid, notif)
        except Exception:
            pass


def emit_session_revoked(user_id: str | None = None, institution_id: str | None = None, reason: str = 'Account access revoked') -> None:
    """Emit force_logout and session_revoked Socket.IO events to affected user or institution room."""
    try:
        from app.extensions import socketio
        payload = {
            'reason': reason or 'Account access revoked',
            'user_id': user_id,
            'institution_id': institution_id,
            'revoked_at': datetime.utcnow().isoformat() + 'Z',
        }
        if user_id:
            room = f'user_{user_id}'
            socketio.emit('force_logout', payload, room=room)
            socketio.emit('session_revoked', payload, room=room)
        elif institution_id:
            room = f'institution_{institution_id}'
            socketio.emit('force_logout', payload, room=room)
            socketio.emit('session_revoked', payload, room=room)
    except Exception:
        pass



def notify_institution_admins(
    institution_id: str,
    notif_type: str,
    title: str,
    message: str,
    pref_key: str | None = None,
    exclude_user_id: str | None = None,
    commit: bool = False,
) -> int:
    """Create in-app notifications for active institution_admin users, respecting in-app alert preferences."""
    from app.models.institution import Institution
    from app.models.user import User

    inst = Institution.query.get(institution_id)
    if not inst:
        return 0
    if pref_key:
        prefs = inst.get_in_app_alert_prefs()
        if not prefs.get(pref_key, True):
            return 0

    admins = User.query.filter_by(
        institution_id=institution_id,
        role='institution_admin',
        is_active=True,
    ).all()
    created = []
    now = datetime.utcnow()
    for admin in admins:
        if exclude_user_id and admin.id == exclude_user_id:
            continue
        n = Notification(
            user_id=admin.id,
            type=notif_type or 'alert',
            title=title[:200],
            message=(message or '')[:500],
            is_read=False,
            created_at=now,
        )
        db.session.add(n)
        created.append((admin.id, n))

    if commit and created:
        db.session.commit()
        for uid, n in created:
            _emit_notification(uid, n)
    return len(created)


def notify_platform_admins(
    notif_type: str,
    title: str,
    message: str,
    exclude_user_id: str | None = None,
    commit: bool = False,
) -> int:
    """Create in-app notifications for active platform_admin users."""
    from app.models.user import User

    admins = User.query.filter_by(role='platform_admin', is_active=True).all()
    created = []
    now = datetime.utcnow()
    for admin in admins:
        if exclude_user_id and admin.id == exclude_user_id:
            continue
        n = Notification(
            user_id=admin.id,
            type=notif_type or 'alert',
            title=title[:200],
            message=(message or '')[:500],
            is_read=False,
            created_at=now,
        )
        db.session.add(n)
        created.append((admin.id, n))

    if commit and created:
        db.session.commit()
        for uid, n in created:
            _emit_notification(uid, n)
    return len(created)


@notif_bp.route('/notifications', methods=['GET'])
@require_auth
def my_notifications():
    """Paginated & filterable notifications + unread count + category counts (any role)."""
    filter_status = (request.args.get('filter') or 'all').strip().lower()
    notif_type = (request.args.get('type') or '').strip().lower()
    search = (request.args.get('q') or request.args.get('search') or '').strip()

    try:
        page = max(1, int(request.args.get('page', 1)))
    except (TypeError, ValueError):
        page = 1
    try:
        per_page = max(1, min(100, int(request.args.get('per_page', 30))))
    except (TypeError, ValueError):
        per_page = 30

    query = Notification.query.filter_by(user_id=g.user_id)
    if filter_status == 'unread':
        query = query.filter_by(is_read=False)
    elif filter_status == 'read':
        query = query.filter_by(is_read=True)

    if notif_type and notif_type != 'all':
        if notif_type == 'sessions':
            query = query.filter(Notification.type.in_([
                'session_reminder', 'session_scheduled', 'session_started', 'session_ended', 'catchup_available'
            ]))
        else:
            query = query.filter(Notification.type == notif_type)

    if search:
        like = f'%{search}%'
        query = query.filter(or_(Notification.title.ilike(like), Notification.message.ilike(like)))

    total = query.count()
    pages = max(1, (total + per_page - 1) // per_page)
    rows = (
        query.order_by(Notification.created_at.desc())
        .offset((page - 1) * per_page)
        .limit(per_page)
        .all()
    )
    unread = Notification.query.filter_by(user_id=g.user_id, is_read=False).count()

    raw_counts = (
        db.session.query(Notification.type, func.count(Notification.id))
        .filter(Notification.user_id == g.user_id)
        .group_by(Notification.type)
        .all()
    )
    type_counts = {str(t or 'alert'): int(c) for t, c in raw_counts}

    return jsonify({
        'notifications': [{
            'id':         n.id,
            'type':       n.type or 'alert',
            'title':      n.title,
            'message':    n.message,
            'is_read':    bool(n.is_read),
            'created_at': n.created_at.isoformat() + 'Z' if n.created_at else None,
        } for n in rows],
        'unread': unread,
        'total': total,
        'page': page,
        'per_page': per_page,
        'pages': pages,
        'type_counts': type_counts,
    }), 200


@notif_bp.route('/notifications/unread', methods=['GET'])
@require_auth
def unread_count():
    """Cheap badge poll."""
    unread = Notification.query.filter_by(
        user_id=g.user_id, is_read=False).count()
    return jsonify({'unread': unread}), 200


@notif_bp.route('/notifications/read-all', methods=['POST'])
@require_auth
def mark_all_read():
    Notification.query.filter_by(
        user_id=g.user_id, is_read=False).update({'is_read': True})
    db.session.commit()
    return jsonify({'message': 'All notifications marked read.'}), 200


@notif_bp.route('/notifications/<notif_id>/read', methods=['POST'])
@require_auth
def mark_one_read(notif_id):
    row = Notification.query.filter_by(
        id=notif_id, user_id=g.user_id).first()
    if not row:
        return jsonify({'error': 'Notification not found.'}), 404
    row.is_read = True
    db.session.commit()
    return jsonify({'message': 'Marked read.'}), 200


@notif_bp.route('/notifications/<notif_id>/unread', methods=['POST'])
@require_auth
def mark_one_unread(notif_id):
    row = Notification.query.filter_by(
        id=notif_id, user_id=g.user_id).first()
    if not row:
        return jsonify({'error': 'Notification not found.'}), 404
    row.is_read = False
    db.session.commit()
    return jsonify({'message': 'Marked unread.'}), 200


@notif_bp.route('/notifications/<notif_id>', methods=['DELETE'])
@require_auth
def delete_notification(notif_id):
    row = Notification.query.filter_by(
        id=notif_id, user_id=g.user_id).first()
    if not row:
        return jsonify({'error': 'Notification not found.'}), 404
    db.session.delete(row)
    db.session.commit()
    return jsonify({'message': 'Notification deleted.'}), 200


@notif_bp.route('/notifications/clear-read', methods=['DELETE'])
@require_auth
def clear_read_notifications():
    deleted = Notification.query.filter_by(
        user_id=g.user_id, is_read=True).delete()
    db.session.commit()
    return jsonify({'message': 'Read notifications cleared.', 'deleted': deleted}), 200
