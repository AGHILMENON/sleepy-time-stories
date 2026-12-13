from uuid import uuid4

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import NightRow, make_engine
from app.db_store import DbPlanStore


def sample_plan():
    return {
        "title": "Owl's Brave Week",
        "goal": "own_room",
        "goal_text": "feeling safe and happy sleeping in their own room",
        "age_band": "5-6",
        "hero": "owl",
        "place": "forest",
        "unsafe_beats_replaced": 0,
        "agent_note": "Here is a gentle week.",
        "nights": [
            {"night": n, "beat": f"Owl has cosy night number {n}.", "minutes": 10,
             "music_mood": None, "outcome": None}
            for n in range(1, 8)
        ],
    }


@pytest.fixture
def store(tmp_path):
    return DbPlanStore(make_engine(f"sqlite:///{(tmp_path / 'test.db').as_posix()}"))


def test_saved_plan_comes_back_the_same(store):
    saved = store.save(sample_plan())
    assert len(saved["id"]) == 32

    plan = store.get(saved["id"])
    assert plan["title"] == "Owl's Brave Week"
    assert plan["goal_text"] == "feeling safe and happy sleeping in their own room"
    assert [n["night"] for n in plan["nights"]] == [1, 2, 3, 4, 5, 6, 7]
    assert plan["nights"][0]["beat"] == "Owl has cosy night number 1."
    assert plan["nights"][0]["outcome"] is None


def test_saving_again_updates_instead_of_duplicating(store):
    plan = store.save(sample_plan())
    plan["agent_note"] = "Night 2 will be shorter."
    plan["nights"][0]["outcome"] = "still_awake"
    plan["nights"][1].update(minutes=5, music_mood="rain", extra_calm=True)
    store.save(plan)

    again = store.get(plan["id"])
    assert again["agent_note"] == "Night 2 will be shorter."
    assert again["nights"][0]["outcome"] == "still_awake"
    assert again["nights"][1]["minutes"] == 5
    assert again["nights"][1]["music_mood"] == "rain"
    assert again["nights"][1]["extra_calm"] is True
    assert len(again["nights"]) == 7


def test_unknown_or_bad_ids_return_nothing(store):
    assert store.get(uuid4().hex) is None
    assert store.get("../../secrets") is None
    assert store.get("") is None


def test_delete_removes_plan_and_its_nights(store):
    plan = store.save(sample_plan())
    assert store.delete(plan["id"]) is True
    assert store.get(plan["id"]) is None
    with Session(store.engine) as session:
        assert session.scalar(select(func.count()).select_from(NightRow)) == 0
    assert store.delete(plan["id"]) is False