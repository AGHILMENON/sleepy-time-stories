from app.guards import find_banned
from app.models import GOALS, PlanRequest
from app.prompts import PLANNER

NIGHTS = 7
GENTLE_BEAT = "The hero has a quiet, cosy evening and drifts happily to sleep."


def plan_week(llm, req: PlanRequest) -> dict:
    """Ask the AI for a 7-night plan, then check and clean every night."""
    goal_text = GOALS[req.goal]
    raw = llm.complete_json(
        PLANNER.format(age=req.age_band, hero=req.hero,
                       place=req.place.replace("_", " "), goal=goal_text),
        "Plan this week's stories.",
    )

    beats = [str(b).strip() for b in raw.get("nights", []) if str(b).strip()]
    beats = (beats + [GENTLE_BEAT] * NIGHTS)[:NIGHTS]          # exactly 7 nights

    nights, replaced = [], 0
    for number, beat in enumerate(beats, start=1):
        if find_banned(beat):                                   # never plan an unsafe night
            beat, replaced = GENTLE_BEAT, replaced + 1
        nights.append({"night": number, "beat": beat, "minutes": req.minutes,
                       "music_mood": None, "outcome": None})

    return {
        "title": str(raw.get("title", "A Week of Sleepy Stories")).strip(),
        "goal": req.goal,
        "goal_text": goal_text,
        "age_band": req.age_band,
        "hero": req.hero,
        "place": req.place,
        "nights": nights,
        "unsafe_beats_replaced": replaced,
        "agent_note": "Your week is planned. Tell me each morning how bedtime went.",
    }