"""Admin authorization is enforced on the back-end."""
from tests.conftest import requires_stack

pytestmark = requires_stack


def test_player_cannot_open_admin(make_user):
    c, _ = make_user("normal")
    assert c.get("/admin/").status_code == 403
    assert c.get("/admin/audit").status_code == 403


def test_guest_redirected_from_admin(client):
    assert client.get("/admin/").status_code == 302


def test_moderator_access_is_limited(make_user):
    c, _ = make_user("mod", role="moderator")
    assert c.get("/admin/").status_code == 200
    assert c.get("/admin/users").status_code == 200
    assert c.get("/admin/reports").status_code == 200
    assert c.get("/admin/achievements").status_code == 403  # admin only
    assert c.get("/admin/audit").status_code == 403


def test_admin_can_ban_and_banned_user_is_logged_out(app, make_user):
    admin, _ = make_user("boss", role="admin")
    victim_client, victim = make_user("victim")
    assert admin.get("/admin/achievements").status_code == 200
    res = admin.post(f"/admin/users/{victim['id']}/ban", data={"reason": "test"})
    assert res.status_code == 302
    assert victim_client.get("/api/v1/auth/me").status_code == 401
    from app.models import AuditLog
    assert AuditLog.query.filter_by(action="ban").count() == 1


def test_moderator_cannot_change_roles(make_user):
    mod, _ = make_user("mod2", role="moderator")
    _, p = make_user("someone")
    assert mod.post(f"/admin/users/{p['id']}/role", data={"role": "admin"}).status_code == 403


def test_admin_changes_role(app, make_user):
    admin, _ = make_user("boss2", role="admin")
    _, p = make_user("promote_me")
    admin.post(f"/admin/users/{p['id']}/role", data={"role": "moderator"})
    from app.extensions import db
    from app.models import User
    assert db.session.get(User, p["id"]).role == "moderator"
