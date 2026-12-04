"""Notifications: stored in DB and pushed live through Socket.IO when the user is connected."""
from __future__ import annotations

import json

from app.extensions import db, socketio
from app.models import AuditLog, Notification


def notify(user_id: int, kind: str, link: str | None = None, push: bool = True, **params) -> Notification:
    note = Notification(user_id=user_id, kind=kind, payload=json.dumps(params, ensure_ascii=False), link=link)
    db.session.add(note)
    db.session.flush()
    if push:
        socketio.emit("notification", {"id": note.id, "kind": kind, "params": params, "link": link},
                      to=f"user:{user_id}")
    return note


def unread_count(user_id: int) -> int:
    return Notification.query.filter_by(user_id=user_id, is_read=False).count()


def audit(actor_id: int | None, action: str, target_type: str | None = None, target_id: int | None = None,
          details: str | None = None, ip: str | None = None) -> None:
    db.session.add(AuditLog(actor_id=actor_id, action=action, target_type=target_type, target_id=target_id,
                            details=(details or "")[:500], ip_address=ip))
