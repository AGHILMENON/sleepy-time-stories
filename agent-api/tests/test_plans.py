import pytest
from fastapi.testclient import TestClient

from app.account_store import AccountStore
from app.db import make_engine
from app.db_store import DbPlanStore
from app.deps import get_accounts
from app.llm import FakeLLM
from app.main import app, get_reviewer, get_store, get_voice, get_writer
from app.voice import FakeVoice

client = TestClient(app)

PLAN_REQ = {"age_band": "5-6", "hero": "owl", "place": "forest", "minutes": 10, "goal": "own_room"}
AI_PLAN = {"title": "Ollie's Cosy Week", "nights": [f"Night {i} beat" for i in range(1, 8)]}
GOOD_550 = " ".join(["The little owl yawned softly by the sea."] * 61)
PASSWORD = "sunshine123"


def signup(email):
    body = {"email": email, "password": PASSWORD, "accept_privacy": True}
    return client.post("/auth/signup", json=body).json()["token"]


def as_parent(token):
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(autouse=True)
def plan_store(tmp_path, monkeypatch):
    """Every test: a fresh test database, fake AI and voice, and a logged-in parent (Asha)."""
    monkeypatch.setenv("JWT_SECRET", "test-only-secret-key-that-is-long-enough-123456")
    engine = make_engine(f"sqlite:///{(tmp_path / 'test.db').as_posix()}")
    store, accounts = DbPlanStore(engine), AccountStore(engine)
    app.dependency_overrides[get_writer] = lambda: FakeLLM([AI_PLAN])
    app.dependency_overrides[get_store] = lambda: store
    app.dependency_overrides[get_accounts] = lambda: accounts
    app.dependency_overrides[get_voice] = lambda: FakeVoice()
    client.headers["Authorization"] = f"Bearer {signup('asha@example.com')}"
    yield store
    client.headers.pop("Authorization", None)
    app.dependency_overrides.clear()


def new_plan(**changes):
    return client.post("/plans", json={**PLAN_REQ, **changes}).json()


def story_answers(sections=3):
    """The fake writer's answers for one 5-minute story: a plan, then each section."""
    words = GOOD_550.split()
    size = len(words) // sections
    chunks = [" ".join(words[i * size:(i + 1) * size]) for i in range(sections - 1)]
    chunks.append(" ".join(words[(sections - 1) * size:]))
    outline = {"title": "Ollie's Nest", "music_mood": "forest", "beats": ["a", "b", "c"]}
    return [outline] + [{"text": c} for c in chunks]


def use_story_fakes():
    writer = FakeLLM(story_answers())
    review = {"safety": "pass", "safety_reasons": [], "calm": 5, "age_fit": 5,
              "quality": 4, "fix_notes": ""}
    app.dependency_overrides[get_writer] = lambda: writer
    app.dependency_overrides[get_reviewer] = lambda: FakeLLM([review])
    return writer


# ---------- plans and feedback ----------

def test_create_and_read_plan():
    plan = new_plan()
    assert len(plan["id"]) == 32
    assert len(plan["nights"]) == 7
    again = client.get(f"/plans/{plan['id']}").json()
    assert again["title"] == "Ollie's Cosy Week"


def test_unknown_plan_is_404():
    assert client.get("/plans/" + "0" * 32).status_code == 404


def test_path_traversal_is_blocked():
    assert client.get("/plans/..%2F..%2Fsecrets").status_code == 404


def test_still_awake_makes_next_night_shorter_and_calmer():
    plan = new_plan()
    updated = client.post(f"/plans/{plan['id']}/feedback",
                          json={"night": 1, "outcome": "still_awake"}).json()
    night1, night2 = updated["nights"][0], updated["nights"][1]
    assert night1["outcome"] == "still_awake"
    assert night2["minutes"] == 5
    assert night2["music_mood"] == "rain"
    assert night2["extra_calm"] is True
    assert "shorter" in updated["agent_note"]


def test_fell_asleep_keeps_the_pace():
    plan = new_plan()
    updated = client.post(f"/plans/{plan['id']}/feedback",
                          json={"night": 1, "outcome": "fell_asleep"}).json()
    assert updated["nights"][1]["minutes"] == 10
    assert updated["nights"][1]["extra_calm"] is False


def test_feedback_is_saved():
    plan = new_plan()
    client.post(f"/plans/{plan['id']}/feedback", json={"night": 1, "outcome": "still_awake"})
    saved = client.get(f"/plans/{plan['id']}").json()
    assert saved["nights"][0]["outcome"] == "still_awake"


def test_last_night_completes_the_week():
    plan = new_plan()
    updated = client.post(f"/plans/{plan['id']}/feedback",
                          json={"night": 7, "outcome": "fell_asleep"}).json()
    assert "whole week" in updated["agent_note"]


def test_never_shorter_than_five_minutes():
    plan = new_plan()
    pid = plan["id"]
    client.post(f"/plans/{pid}/feedback", json={"night": 1, "outcome": "still_awake"})
    updated = client.post(f"/plans/{pid}/feedback",
                          json={"night": 2, "outcome": "still_awake"}).json()
    assert updated["nights"][2]["minutes"] == 5


# ---------- deleting a plan ----------

def test_delete_plan_removes_it():
    plan = new_plan()
    assert client.delete(f"/plans/{plan['id']}").status_code == 204
    assert client.get(f"/plans/{plan['id']}").status_code == 404
    assert client.post(f"/plans/{plan['id']}/feedback",
                       json={"night": 1, "outcome": "fell_asleep"}).status_code == 404


def test_delete_unknown_plan_is_404():
    assert client.delete("/plans/" + "0" * 32).status_code == 404


# ---------- locking: each parent sees only their own ----------

def test_plans_need_login():
    stranger = TestClient(app)                                   # no token at all
    assert stranger.post("/plans", json=PLAN_REQ).status_code == 401
    assert stranger.get("/plans").status_code == 401


def test_other_parent_cannot_see_or_change_my_plan():
    plan = new_plan()
    ravi = as_parent(signup("ravi@example.com"))
    pid = plan["id"]
    assert client.get(f"/plans/{pid}", headers=ravi).status_code == 404
    assert client.post(f"/plans/{pid}/feedback", headers=ravi,
                       json={"night": 1, "outcome": "fell_asleep"}).status_code == 404
    assert client.post(f"/plans/{pid}/nights/1/story", headers=ravi).status_code == 404
    assert client.delete(f"/plans/{pid}", headers=ravi).status_code == 404
    assert client.get(f"/plans/{pid}").status_code == 200        # still there for Asha


def test_list_shows_only_my_plans():
    new_plan()
    new_plan()
    ravi = as_parent(signup("ravi@example.com"))
    client.post("/plans", json=PLAN_REQ, headers=ravi)
    assert len(client.get("/plans").json()) == 2
    assert len(client.get("/plans", headers=ravi).json()) == 1


# ---------- delete my account ----------

def test_delete_my_account_removes_everything(plan_store):
    plan = new_plan()
    res = client.request("DELETE", "/me", json={"password": PASSWORD})
    assert res.status_code == 204
    assert client.get("/me").status_code == 401                  # the account is gone
    assert plan_store.get(plan["id"]) is None                    # and so is the plan


def test_delete_account_needs_the_right_password(plan_store):
    plan = new_plan()
    res = client.request("DELETE", "/me", json={"password": "wrong-one"})
    assert res.status_code == 403
    assert plan_store.get(plan["id"]) is not None                # nothing was deleted


# ---------- tonight's story from the plan ----------

def test_story_for_a_night_uses_its_beat_and_is_saved():
    plan = new_plan(minutes=5)
    writer = use_story_fakes()
    body = client.post(f"/plans/{plan['id']}/nights/1/story").json()
    assert body["status"] == "approved"
    assert body["night"] == 1
    assert "Night 1 beat" in writer.calls[0][0]                  # the beat became the theme
    saved = client.get(f"/plans/{plan['id']}").json()
    assert saved["nights"][0]["audio_url"] == body["audio_url"]  # the plan remembers it


def test_hard_night_gives_calmer_story_with_rain():
    plan = new_plan()                                            # 10 minutes
    client.post(f"/plans/{plan['id']}/feedback", json={"night": 1, "outcome": "still_awake"})
    writer = use_story_fakes()                                   # night 2 is now 5 minutes
    body = client.post(f"/plans/{plan['id']}/nights/2/story").json()
    assert body["minutes"] == 5
    assert body["music_mood"] == "rain"
    assert "slow, deep breaths" in writer.calls[1][0]            # first section starts calm


def test_night_must_be_1_to_7():
    plan = new_plan()
    assert client.post(f"/plans/{plan['id']}/nights/8/story").status_code == 422