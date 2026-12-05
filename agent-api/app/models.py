from typing import Literal

from pydantic import BaseModel, Field

AgeBand = Literal["3-4", "5-6", "7-8"]
Hero = Literal["elephant", "owl", "turtle", "bunny"]
Place = Literal["forest", "seaside", "starry_sky"]
Minutes = Literal[5, 10, 15]

# Weekly goals a parent can pick (an allowlist: nothing else is accepted).
GOALS = {
    "own_room": "feeling happy and safe sleeping in their own room",
    "dark": "feeling calm and cosy when the lights go off",
    "new_sibling": "welcoming a new baby brother or sister",
    "new_school": "feeling ready and brave for a new school",
    "earlier_bedtime": "enjoying going to bed a little earlier",
    "sharing": "enjoying sharing with others",
}
GoalKey = Literal["own_room", "dark", "new_sibling", "new_school", "earlier_bedtime", "sharing"]


class StoryRequest(BaseModel):
    model_config = {"extra": "forbid"}   # safety: rejects unknown fields like child_name
    age_band: AgeBand
    hero: Hero
    place: Place
    minutes: Minutes
    theme: str | None = Field(default=None, max_length=120)
    extra_calm: bool = False             # start with slow breaths (after a hard night)


class SafetyReview(BaseModel):
    safety: Literal["pass", "fail"]
    safety_reasons: list[str] = []
    calm: int = Field(ge=1, le=5)
    age_fit: int = Field(ge=1, le=5)
    quality: int = Field(ge=1, le=5)
    fix_notes: str = ""

    @property
    def total(self) -> int:
        return self.calm + self.age_fit + self.quality


class PlanRequest(BaseModel):
    """What a parent sends to start a 7-night plan."""
    model_config = {"extra": "forbid"}
    age_band: AgeBand
    hero: Hero
    place: Place
    minutes: Minutes
    goal: GoalKey


class Feedback(BaseModel):
    """How last night went."""
    model_config = {"extra": "forbid"}
    night: int = Field(ge=1, le=7)
    outcome: Literal["fell_asleep", "still_awake"]