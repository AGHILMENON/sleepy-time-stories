import httpx
import pytest
from fastapi.testclient import TestClient

from app.account_store import AccountStore
from app.agent_client import AgentClient, AgentError
from app.audio_store import AudioStore
from app.db import make_engine
from app.db_store import DbPlanStore
from app.deps import get_accounts, get_agent, get_audio, get_store
from app.main import app

client = TestClient(app)

PASSWORD = "sunshine123"
PLAN_REQ = {"age_band": "5-6", "hero": "owl", "place": "forest", "minutes": 10, "goal": "own_room"}


class FakeAgent:
    """Pretends to be the Agent API and remembers everything it was sent."""

    def __init__(self):
        self.calls = []

    def plan(self, choices):
        self.calls.append(("plan", choices))
        nights = [{"night": n, "beat": f"Night {n} beat", "minutes": choices["minutes"],
                   "music_mood": None, "outcome": None} for n in range(1, 8)]
        return {"title": "Ollie's Cosy Week", "goal": choices["goal"], "age_band": choices["age_band"],
                "hero": choices["hero"], "place": choices["place"],
                "agent_note": "A gentle week.", "nights": nights}

    def story(self, choices):
        self.calls.append(("story", choices))
        return {"title": "Ollie's Nest", "text": "Goodnight, {CHILD}.", "music_mood": "forest",
                "minutes": choices["minutes"], "status": "approved"}

    def narrate(self, title, text, music_mood):
        self.calls.append(("narrate", music_mood))
        return b"RIFF-fake-wav-bytes", 3.0


class DownAgent:
    """Pretends the Agent API is switched off."""

    def _down(self, *args):
        raise AgentError("Story service is not reachable (ConnectError)")

    plan = story = narrate = _down


def signup(email):
    body = {"email": email, "password": PASSWORD, "accept_privacy": True}
    return client.post("/auth/signup", json=body).json()["token"]


def as_parent(token):
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(autouse=True)
def world(tmp_path, monkeypatch):
    monkeypatch.setenv("JWT_SECRET", "test-only-secret-key-that-is-long-enough-123456")
    engine = make_engine(f"sqlite:///{(tmp_path / 'test.db').as_posix()}")
    store, accounts = DbPlanStore(engine), AccountStore(engine)
    agent, audio = FakeAgent(), AudioStore(tmp_path / "audio")
    app.dependency_overrides[get_store] = lambda: store
    app.dependency_overrides[get_accounts] = lambda: accounts
    app.dependency_overrides[get_agent] = lambda: agent
    app.dependency_overrides[get_audio] = lambda: audio
    client.headers["Authorization"] = f"Bearer {signup('asha@example.com')}"
    yield {"agent": agent, "store": store, "tmp": tmp_path}
    client.headers.pop("Authorization", None)
    app.dependency_overrides.clear()


def new_plan():
    return client.post("/plans", json=PLAN_REQ).json()


def night_story(plan, night=1):
    return client.post(f"/plans/{plan['id']}/nights/{night}/story").json()


# ---------- the privacy boundary ----------

def test_plan_comes_from_the_agent_and_is_saved_to_my_account(world):
    plan = new_plan()
    assert len(plan["nights"]) == 7
    assert client.get(f"/plans/{plan['id']}").status_code == 200
    assert world["agent"].calls[0] == ("plan", PLAN_REQ)          # only story choices were sent


def test_agent_never_receives_family_data(world):
    plan = new_plan()
    night_story(plan)
    for _, sent in world["agent"].calls:
        assert "asha@example.com" not in str(sent)
        assert plan["parent_id"] not in str(sent)


# ---------- adapting ----------

def test_still_awake_makes_next_night_calmer():
    plan = new_plan()
    updated = client.post(f"/plans/{plan['id']}/feedback",
                          json={"night": 1, "outcome": "still_awake"}).json()
    assert updated["nights"][1]["minutes"] == 5
    assert updated["nights"][1]["music_mood"] == "rain"


def test_hard_night_story_is_short_calm_and_rainy(world):
    plan = new_plan()
    client.post(f"/plans/{plan['id']}/feedback", json={"night": 1, "outcome": "still_awake"})
    night_story(plan, night=2)
    story_sent = [c for c in world["agent"].calls if c[0] == "story"][-1][1]
    assert story_sent["minutes"] == 5
    assert story_sent["extra_calm"] is True
    assert story_sent["theme"] == "Night 2 beat"
    assert [c for c in world["agent"].calls if c[0] == "narrate"][-1] == ("narrate", "rain")


# ---------- private audio ----------

def test_night_audio_is_private():
    plan = new_plan()
    body = night_story(plan)
    mine = client.get(body["audio_url"])
    assert mine.status_code == 200
    assert mine.content.startswith(b"RIFF")
    ravi = as_parent(signup("ravi@example.com"))
    assert client.get(body["audio_url"], headers=ravi).status_code == 404   # not his
    assert TestClient(app).get(body["audio_url"]).status_code == 401       # not logged in
    saved = client.get(f"/plans/{plan['id']}").json()
    assert saved["nights"][0]["audio_id"] == body["audio_id"]


def test_one_off_story_needs_login_and_is_playable():
    req = {"age_band": "5-6", "hero": "owl", "place": "forest", "minutes": 5}
    assert TestClient(app).post("/stories", json=req).status_code == 401
    body = client.post("/stories", json=req).json()
    assert client.get(body["audio_url"]).status_code == 200


def test_replaying_a_night_replaces_its_old_audio():
    plan = new_plan()
    first, second = night_story(plan), night_story(plan)
    assert client.get(first["audio_url"]).status_code == 404
    assert client.get(second["audio_url"]).status_code == 200


def test_deleting_a_plan_deletes_its_audio():
    plan = new_plan()
    body = night_story(plan)
    assert client.delete(f"/plans/{plan['id']}").status_code == 204
    assert client.get(body["audio_url"]).status_code == 404


def test_deleting_my_account_deletes_plans_and_audio(world):
    plan = new_plan()
    night_story(plan)
    res = client.request("DELETE", "/me", json={"password": PASSWORD})
    assert res.status_code == 204
    assert world["store"].get(plan["id"]) is None
    assert not (world["tmp"] / "audio" / plan["parent_id"]).exists()


def test_other_parent_cannot_see_my_plan():
    plan = new_plan()
    ravi = as_parent(signup("ravi@example.com"))
    assert client.get(f"/plans/{plan['id']}", headers=ravi).status_code == 404


# ---------- when the agent is down ----------

def test_agent_down_gives_a_clear_502():
    app.dependency_overrides[get_agent] = lambda: DownAgent()
    res = client.post("/plans", json=PLAN_REQ)
    assert res.status_code == 502
    assert "not reachable" in res.json()["detail"]


def test_agent_client_sends_the_service_key():
    seen = {}

    def fake_network(request):
        seen["key"] = request.headers.get("X-Service-Key")
        seen["url"] = str(request.url)
        return httpx.Response(200, json={"title": "t", "nights": []})

    agent = AgentClient("http://agent", "secret-key", httpx.Client(transport=httpx.MockTransport(fake_network)))
    agent.plan({"goal": "dark"})
    assert seen == {"key": "secret-key", "url": "http://agent/agent/plan"}