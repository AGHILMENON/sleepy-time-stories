import pytest
from pydantic import ValidationError

from app.llm import FakeLLM
from app.models import Feedback, PlanRequest
from app.planner import GENTLE_BEAT, plan_week

REQ = PlanRequest(age_band="5-6", hero="owl", place="forest", minutes=10, goal="own_room")


def ai_plan(nights, title="Ollie's Cosy Week"):
    return {"title": title, "nights": nights}


def test_plan_has_exactly_seven_nights():
    plan = plan_week(FakeLLM([ai_plan([f"Night {i}" for i in range(1, 8)])]), REQ)
    assert len(plan["nights"]) == 7
    assert plan["nights"][0] == {"night": 1, "beat": "Night 1", "minutes": 10,
                                 "music_mood": None, "outcome": None}


def test_short_plan_is_padded():
    plan = plan_week(FakeLLM([ai_plan(["Only one night"])]), REQ)
    assert len(plan["nights"]) == 7
    assert plan["nights"][6]["beat"] == GENTLE_BEAT


def test_unsafe_night_is_replaced():
    nights = ["Cosy nest"] * 6 + ["Ollie meets a friendly dragon"]
    plan = plan_week(FakeLLM([ai_plan(nights)]), REQ)
    assert plan["nights"][6]["beat"] == GENTLE_BEAT
    assert plan["unsafe_beats_replaced"] == 1


def test_ai_sees_goal_description_not_key():
    fake = FakeLLM([ai_plan(["Night"] * 7)])
    plan_week(fake, REQ)
    assert "own room" in fake.calls[0][0]


def test_unknown_goal_rejected():
    with pytest.raises(ValidationError):
        PlanRequest(age_band="5-6", hero="owl", place="forest", minutes=10, goal="scary_stuff")


def test_feedback_night_must_be_1_to_7():
    with pytest.raises(ValidationError):
        Feedback(night=8, outcome="fell_asleep")
