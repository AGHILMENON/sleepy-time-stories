
import pytest
from fastapi.testclient import TestClient

from app.llm import FakeLLM
from app.main import app, get_store, get_writer
from app.store import PlanStore

client = TestClient(app)

PLAN_REQ = {"age_band": "5-6", "hero": "owl", "place": "forest", "minutes": 10, "goal": "own_room"}
AI_PLAN = {"title": "Ollie's Cosy Week", "nights": [f"Night {i} beat" for i in range(1, 8)]}


@pytest.fixture(autouse=True)
def fakes(tmp_path):
    """Every test gets a fake planner AI and an empty temporary plan folder."""
    app.dependency_overrides[get_writer] = lambda: FakeLLM([AI_PLAN])
    app.dependency_overrides[get_store] = lambda: PlanStore(tmp_path)
    yield
    app.dependency_overrides.clear()


def new_plan():
    return client.post("/plans", json=PLAN_REQ).json()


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
