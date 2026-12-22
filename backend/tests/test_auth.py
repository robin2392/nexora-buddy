from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.auth.security import hash_password, verify_password
from app.models import AuthSession, User
from tests.conftest import EMPLOYEE, EMPLOYEE_2, HR, IT, PASSWORD


def test_passwords_are_hashed_in_db(db_session):
    users = db_session.scalars(select(User)).all()
    assert len(users) == 5
    for u in users:
        assert u.password_hash != PASSWORD
        assert u.password_hash.startswith("$2")  # bcrypt
        assert verify_password(PASSWORD, u.password_hash)


def test_hash_is_salted():
    assert hash_password("same") != hash_password("same")


def test_login_success_sets_httponly_cookie(client):
    r = client.post("/api/auth/login", json={"email": EMPLOYEE, "password": PASSWORD})
    assert r.status_code == 200
    body = r.json()
    assert body["email"] == EMPLOYEE and body["role"] == "EMPLOYEE"
    assert "password" not in str(body).lower()
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie


def test_login_email_is_case_insensitive(client):
    r = client.post("/api/auth/login", json={"email": EMPLOYEE.upper(), "password": PASSWORD})
    assert r.status_code == 200


def test_login_wrong_password_and_unknown_user_look_identical(client):
    bad_pw = client.post("/api/auth/login", json={"email": EMPLOYEE, "password": "nope"})
    unknown = client.post("/api/auth/login", json={"email": "ghost@nexora.example", "password": "nope"})
    assert bad_pw.status_code == unknown.status_code == 401
    assert bad_pw.json() == unknown.json()


def test_me_requires_authentication(client):
    assert client.get("/api/auth/me").status_code == 401


def test_me_returns_session_identity(login):
    c = login(HR)
    me = c.get("/api/auth/me").json()
    assert me["email"] == HR and me["role"] == "HR"


def test_logout_invalidates_session(login):
    c = login(EMPLOYEE)
    assert c.get("/api/auth/me").status_code == 200
    stolen = dict(c.cookies)
    assert c.post("/api/auth/logout").status_code == 204
    assert c.get("/api/auth/me").status_code == 401
    # the old token must be dead server-side, not merely deleted from the browser
    c.cookies.update(stolen)
    assert c.get("/api/auth/me").status_code == 401


def test_raw_token_is_not_stored(login, db_session):
    c = login(EMPLOYEE)
    token = c.cookies.get("nexora_session")
    stored = db_session.scalars(select(AuthSession)).all()
    assert len(stored) == 1 and stored[0].token_hash != token


def test_expired_session_is_rejected(login, db_session):
    c = login(EMPLOYEE)
    sess = db_session.scalars(select(AuthSession)).one()
    sess.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    db_session.commit()
    assert c.get("/api/auth/me").status_code == 401


def test_forged_cookie_is_rejected(client):
    client.cookies.set("nexora_session", "not-a-real-token")
    assert client.get("/api/auth/me").status_code == 401


def test_inactive_user_cannot_login(client, db_session):
    u = db_session.scalars(select(User).where(User.email == EMPLOYEE)).one()
    u.is_active = False
    db_session.commit()
    assert client.post("/api/auth/login", json={"email": EMPLOYEE, "password": PASSWORD}).status_code == 401


# ---- role-based authorization on the backend ----

def test_employee_dashboard_requires_login(client):
    assert client.get("/api/employee/dashboard").status_code == 401


def test_employee_dashboard_is_scoped_to_session_user(login):
    d = login(EMPLOYEE).get("/api/employee/dashboard").json()
    assert d["welcome"].startswith("Welcome to Nexora, Priya")
    assert d["progress"] == {"done": 2, "total": 8, "percent": 25}
    assert len(d["checklist"]) == 8
    assert {r["status"] for r in d["pending_requests"]} == {"PENDING_APPROVAL"}
    assert {r["status"] for r in d["resolved_requests"]} == {"APPROVED"}
    assert len(d["upcoming_meetings"]) == 2

    other = login(EMPLOYEE_2).get("/api/employee/dashboard").json()
    assert other["progress"]["done"] == 5  # different user -> different data


def test_hr_and_it_cannot_open_employee_dashboard(login):
    assert login(HR).get("/api/employee/dashboard").status_code == 403
    assert login(IT).get("/api/employee/dashboard").status_code == 403


def test_only_hr_can_view_onboarding_progress(login):
    assert login(EMPLOYEE).get("/api/hr/onboarding").status_code == 403
    assert login(IT).get("/api/hr/onboarding").status_code == 403
    rows = login(HR).get("/api/hr/onboarding")
    assert rows.status_code == 200
    assert {r["full_name"] for r in rows.json()} == {"Priya Nair", "Arjun Mehta", "Meera Joseph"}


def test_client_supplied_identity_is_ignored(login):
    c = login(EMPLOYEE)
    r = c.get("/api/employee/dashboard?user_id=2", headers={"X-User-Id": "2"})
    assert r.json()["welcome"].startswith("Welcome to Nexora, Priya")
