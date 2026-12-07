import pytest
from fastapi.testclient import TestClient

from app.llm import FakeLLM
from app.main import app, get_reviewer, get_voice, get_writer
from app.voice import FakeVoice

client = TestClient(app)

KEY = "test-service-key-0123456789abcdef"
WITH_KEY = {"X-Service-Key": KEY}

PLAN_REQ = {"age_band": "5-6", "hero": "owl", "place": "forest", "minutes": 10, "goal": "own_room"}
AI_PLAN = {"title": "Ollie's Cosy Week", "nights": [f"Night {i} beat" for i in range(1, 8)]}
STORY_REQ = {"age_band": "5-6", "hero": "owl", "place": "forest", "minutes": 5}
GOOD_550 = " ".join(["The little owl yawned softly by the sea."] * 61)


def story_answers(sections=3):
    words = GOOD_550.split()
    size = len(words) // sections
    chunks = [" ".join(words[i * size:(i + 1) * size]) for i in range(sections - 1)]
    chunks.append(" ".join(words[(sections - 1) * size:]))
    outline = {"title": "Ollie's Nest", "music_mood": "forest", "beats": ["a", "b", "c"]}
    return [outline] + [{"text": c} for c in chunks]


@pytest.fixture(autouse=True)
def fakes(monkeypatch):
    monkeypatch.setenv("AGENT_SERVICE_KEY", KEY)
    app.dependency_overrides[get_voice] = lambda: FakeVoice()
    yield
    app.dependency_overrides.clear()


def test_agent_needs_the_service_key():
    assert client.post("/agent/plan", json=PLAN_REQ).status_code == 401


def test_wrong_service_key_is_refused():
    res = client.post("/agent/plan", json=PLAN_REQ, headers={"X-Service-Key": "guess"})
    assert res.status_code == 401


def test_agent_plans_seven_nights():
    app.dependency_overrides[get_writer] = lambda: FakeLLM([AI_PLAN])
    plan = client.post("/agent/plan", json=PLAN_REQ, headers=WITH_KEY).json()
    assert len(plan["nights"]) == 7
    assert "parent_id" not in plan                       # the agent knows nothing about families


def test_agent_writes_a_checked_story():
    review = {"safety": "pass", "safety_reasons": [], "calm": 5, "age_fit": 5,
              "quality": 4, "fix_notes": ""}
    app.dependency_overrides[get_writer] = lambda: FakeLLM(story_answers())
    app.dependency_overrides[get_reviewer] = lambda: FakeLLM([review])
    story = client.post("/agent/story", json=STORY_REQ, headers=WITH_KEY).json()
    assert story["status"] == "approved"
    assert story["text"]


def test_agent_narrates_and_returns_wav_bytes():
    body = {"title": "Ollie's Nest", "text": "Goodnight, {CHILD}.", "music_mood": "night"}
    res = client.post("/agent/narrate", json=body, headers=WITH_KEY)
    assert res.status_code == 200
    assert res.headers["content-type"] == "audio/wav"
    assert res.content[:4] == b"RIFF"                    # every WAV file starts with "RIFF"
    assert float(res.headers["X-Duration-Seconds"]) > 0