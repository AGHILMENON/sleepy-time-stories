from app.guards import clean_theme
from app.models import StoryRequest
from app.prompts import (
    ENDING_RULE_LAST, ENDING_RULE_NOT_LAST, OUTLINE, SECTION,
    WORDS_PER_MINUTE, WORDS_PER_SECTION,
)

MOODS = {"forest", "rain", "waves", "night"}
FILLER_BEAT = "The hero grows calm and sleepy."
BREATHING_RULE = " Begin this section with the hero taking three slow, deep breaths."


def sections_for(minutes: int) -> int:
    """How many sections a story of this length needs (5 min -> 3, 10 -> 6, 15 -> 9)."""
    return max(2, round(minutes * WORDS_PER_MINUTE / WORDS_PER_SECTION))


def write_story(llm, req: StoryRequest, fix_notes: str = "") -> dict:
    """Plan the story as beats, write each beat as a section, then join them."""
    words = req.minutes * WORDS_PER_MINUTE
    total = sections_for(req.minutes)
    place = req.place.replace("_", " ")
    theme, theme_softened = clean_theme(req.theme)          # input guard
    note = f" Note from the reviewer about the last draft: {fix_notes}" if fix_notes else ""

    # 1. PLAN: title, mood and beats
    plan = llm.complete_json(
        OUTLINE.format(age=req.age_band, hero=req.hero, place=place, sections=total,
                       theme=theme or "none"),
        "Plan tonight's story." + note,
    )
    title = str(plan.get("title", "A Sleepy Story")).strip() or "A Sleepy Story"
    mood = plan.get("music_mood", "night")
    if mood not in MOODS:
        mood = "night"

    beats = [str(b).strip() for b in plan.get("beats", []) if str(b).strip()]
    beats = (beats + [FILLER_BEAT] * total)[:total]   # exactly `total` beats

    # 2. WRITE: one section per beat
    sections = []
    for number, beat in enumerate(beats, start=1):
        previous = sections[-1][-400:] if sections else "none (this is the beginning)"
        ending_rule = ENDING_RULE_LAST if number == total else ENDING_RULE_NOT_LAST
        if number == 1 and req.extra_calm:
            ending_rule += BREATHING_RULE                    # calmer start after a hard night
        part = llm.complete_json(
            SECTION.format(
                age=req.age_band, title=title, hero=req.hero, place=place,
                number=number, total=total, beat=beat, previous=previous,
                ending_rule=ending_rule,
            ),
            "Write this section." + note,
        )
        text = str(part.get("text", "")).strip()
        if not text:
            raise ValueError(f"The AI returned an empty section {number}.")
        sections.append(text)

    # 3. JOIN
    story = "\n\n".join(sections)
    return {
        "title": title,
        "text": story,
        "music_mood": mood,
        "minutes": req.minutes,
        "target_words": words,
        "word_count": len(story.split()),
        "theme_softened": theme_softened,
    }