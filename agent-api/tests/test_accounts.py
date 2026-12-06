import pytest
from fastapi.testclient import TestClient

from app.account_store import AccountStore
from app.db import make_engine
from app.deps import get_accounts
from app.main import app

client = TestClient(app)

SIGNUP = {"email": "Asha@Example.com", "password": "sunshine123", "accept_privacy": True}


@pytest.fixture(autouse=True)
def accounts(tmp_path, monkeypatch):
    """Every test gets its own empty test database and a test-only secret key."""
    monkeypatch.setenv("JWT_SECRET", "test-only-secret-key-that-is-long-enough-123456")
    store = AccountStore(make_engine(f"sqlite:///{(tmp_path / 'test.db').as_posix()}"))
    app.dependency_overrides[get_accounts] = lambda: store
    yield store
    app.dependency_overrides.clear()


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def test_signup_gives_a_token_that_works():
    res = client.post("/auth/signup", json=SIGNUP)
    assert res.status_code == 201
    me = client.get("/me", headers=auth(res.json()["token"])).json()
    assert me["email"] == "asha@example.com"            # stored in lowercase
    assert "password_hash" not in me                    # never sent out


def test_signup_needs_privacy_consent():
    res = client.post("/auth/signup", json={**SIGNUP, "accept_privacy": False})
    assert res.status_code == 400


def test_consent_is_recorded():
    token = client.post("/auth/signup", json=SIGNUP).json()["token"]
    me = client.get("/me", headers=auth(token)).json()
    assert me["consent_version"] == "2026-12"
    assert me["consent_at"] is not None


def test_same_email_cannot_sign_up_twice():
    client.post("/auth/signup", json=SIGNUP)
    again = client.post("/auth/signup", json={**SIGNUP, "email": "asha@example.com"})
    assert again.status_code == 409


def test_short_password_is_rejected():
    res = client.post("/auth/signup", json={**SIGNUP, "password": "short"})
    assert res.status_code == 422


def test_password_is_stored_as_a_hash(accounts):
    client.post("/auth/signup", json=SIGNUP)
    stored = accounts.find_by_email("asha@example.com")["password_hash"]
    assert stored != "sunshine123"
    assert stored.startswith("$argon2")


def test_login_with_right_password():
    client.post("/auth/signup", json=SIGNUP)
    res = client.post("/auth/login", json={"email": "asha@example.com", "password": "sunshine123"})
    assert res.status_code == 200
    assert client.get("/me", headers=auth(res.json()["token"])).status_code == 200


def test_wrong_password_and_unknown_email_get_the_same_answer():
    client.post("/auth/signup", json=SIGNUP)
    wrong_pw = client.post("/auth/login", json={"email": "asha@example.com", "password": "wrong-one"})
    no_user = client.post("/auth/login", json={"email": "nobody@example.com", "password": "sunshine123"})
    assert wrong_pw.status_code == no_user.status_code == 401
    assert wrong_pw.json() == no_user.json()            # attacker learns nothing


def test_me_needs_a_valid_token():
    assert client.get("/me").status_code == 401
    assert client.get("/me", headers=auth("not.a.real.token")).status_code == 401