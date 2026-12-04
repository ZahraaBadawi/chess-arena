"""Friends, blocks and reports."""
from __future__ import annotations

from sqlalchemy import and_, or_

from app.extensions import db
from app.models import BlockedUser, Friendship, Report, User
from app.services.notification_service import notify
from app.utils.helpers import utcnow


class SocialError(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def is_blocked(a: int, b: int) -> bool:
    """True if either user blocked the other."""
    return BlockedUser.query.filter(or_(and_(BlockedUser.blocker_id == a, BlockedUser.blocked_id == b),
                                        and_(BlockedUser.blocker_id == b, BlockedUser.blocked_id == a))).first() is not None


def _pair(a: int, b: int):
    return Friendship.query.filter(or_(and_(Friendship.requester_id == a, Friendship.addressee_id == b),
                                       and_(Friendship.requester_id == b, Friendship.addressee_id == a))).first()


def friends_of(user_id: int) -> list[User]:
    rows = Friendship.query.filter(Friendship.status == "accepted",
                                   or_(Friendship.requester_id == user_id, Friendship.addressee_id == user_id)).all()
    ids = [r.addressee_id if r.requester_id == user_id else r.requester_id for r in rows]
    return User.query.filter(User.id.in_(ids)).order_by(User.is_online.desc(), User.username).all() if ids else []


def pending_requests(user_id: int) -> list[Friendship]:
    return Friendship.query.filter_by(addressee_id=user_id, status="pending").order_by(Friendship.created_at.desc()).all()


def sent_requests(user_id: int) -> list[Friendship]:
    return Friendship.query.filter_by(requester_id=user_id, status="pending").all()


def send_request(user: User, username: str) -> Friendship:
    target = User.query.filter_by(username=username).first()
    if target is None:
        raise SocialError("user_not_found")
    if target.id == user.id:
        raise SocialError("cannot_friend_self")
    if is_blocked(user.id, target.id):
        raise SocialError("user_blocked")
    existing = _pair(user.id, target.id)
    if existing:
        if existing.status == "accepted":
            raise SocialError("already_friends")
        if existing.requester_id == target.id:  # they already asked me → accept
            return respond(user, existing.id, accept=True)
        raise SocialError("request_already_sent")
    fr = Friendship(requester_id=user.id, addressee_id=target.id, status="pending")
    db.session.add(fr)
    db.session.flush()
    notify(target.id, "friend_request", link="/friends", username=user.username)
    db.session.commit()
    return fr


def respond(user: User, request_id: int, accept: bool) -> Friendship:
    fr = db.session.get(Friendship, request_id)
    if fr is None or fr.addressee_id != user.id or fr.status != "pending":
        raise SocialError("request_not_found")
    if accept:
        fr.status = "accepted"
        fr.responded_at = utcnow()
        notify(fr.requester_id, "friend_accepted", link="/friends", username=user.username)
        from app.services.achievement_service import check_achievements
        db.session.flush()
        check_achievements(user.id)
        check_achievements(fr.requester_id)
    else:
        db.session.delete(fr)
    db.session.commit()
    return fr


def remove_friend(user: User, username: str) -> None:
    target = User.query.filter_by(username=username).first()
    if target is None:
        raise SocialError("user_not_found")
    fr = _pair(user.id, target.id)
    if fr is None:
        raise SocialError("not_friends")
    db.session.delete(fr)
    db.session.commit()


def block(user: User, username: str) -> None:
    target = User.query.filter_by(username=username).first()
    if target is None:
        raise SocialError("user_not_found")
    if target.id == user.id:
        raise SocialError("cannot_block_self")
    if not BlockedUser.query.filter_by(blocker_id=user.id, blocked_id=target.id).first():
        db.session.add(BlockedUser(blocker_id=user.id, blocked_id=target.id))
    fr = _pair(user.id, target.id)
    if fr:
        db.session.delete(fr)
    db.session.commit()


def unblock(user: User, username: str) -> None:
    target = User.query.filter_by(username=username).first()
    if target is None:
        raise SocialError("user_not_found")
    BlockedUser.query.filter_by(blocker_id=user.id, blocked_id=target.id).delete()
    db.session.commit()


def blocked_list(user_id: int) -> list[BlockedUser]:
    return BlockedUser.query.filter_by(blocker_id=user_id).all()


REPORT_REASONS = ("cheating", "abuse", "spam", "other")


def report_user(reporter: User, username: str, reason: str, details: str = "",
                game_id: int | None = None, message_id: int | None = None) -> Report:
    target = User.query.filter_by(username=username).first()
    if target is None:
        raise SocialError("user_not_found")
    if target.id == reporter.id:
        raise SocialError("cannot_report_self")
    if reason not in REPORT_REASONS:
        raise SocialError("invalid_reason")
    recent = Report.query.filter_by(reporter_id=reporter.id, reported_id=target.id, status="open").count()
    if recent >= 3:
        raise SocialError("too_many_reports")
    rep = Report(reporter_id=reporter.id, reported_id=target.id, reason=reason, details=(details or "")[:500],
                 game_id=game_id, message_id=message_id)
    db.session.add(rep)
    db.session.commit()
    return rep
