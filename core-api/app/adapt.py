
from app.models import Feedback

SHORTEST = 5


def apply_feedback(plan: dict, fb: Feedback) -> dict:
    """Record how a night went and adapt the next night. Rules, not AI."""
    nights = plan["nights"]
    nights[fb.night - 1]["outcome"] = fb.outcome

    if fb.night == len(nights):
        plan["agent_note"] = ("That's the whole week. Well done! "
                              "Start a new plan whenever you like.")
        return plan

    today, tonight = nights[fb.night - 1], nights[fb.night]

    if fb.outcome == "still_awake":
        tonight["minutes"] = max(SHORTEST, today["minutes"] - 5)
        tonight["music_mood"] = "rain"
        tonight["extra_calm"] = True
        plan["agent_note"] = (
            f"Last night was a little hard, so tonight's story is shorter "
            f"({tonight['minutes']} min), with soft rain and a slow breathing start."
        )
    else:
        tonight["minutes"] = today["minutes"]
        tonight["extra_calm"] = False
        plan["agent_note"] = "Last night went well, so tonight keeps the same gentle pace."

    return plan
