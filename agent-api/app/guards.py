import re

from app.prompts import WORDS_PER_MINUTE

# Words that must never appear in a bedtime story (whole words, any case).
BANNED_WORDS = {
    "kill", "killed", "dead", "die", "died", "death", "blood", "monster", "monsters",
    "ghost", "witch", "demon", "gun", "knife", "sword", "fight", "fighting", "attack",
    "scream", "screamed", "terrified", "nightmare", "lost", "hurt", "sick", "hospital",
    "cry", "crying", "dragon",
}

# Words in a parent's theme that would push the story towards excitement.
EXCITING_WORDS = {"exciting", "scary", "spooky", "battle", "war", "adventure", "chase"}

SAFE_THEME = "a calm, cosy adventure"

# Length rule: too short defeats the purpose (the child is not sleepy yet),
# a little too long is harmless. So the limits are deliberately uneven.
MIN_LENGTH = 0.85   # at least 85% of the target
MAX_LENGTH = 1.30   # at most 130% of the target


def find_banned(text: str) -> list[str]:
    """Return any banned words found in the text, sorted."""
    words = set(re.findall(r"[a-z']+", text.lower()))
    return sorted(words & BANNED_WORDS)


def clean_theme(theme: str | None) -> tuple[str | None, bool]:
    """Input guard: replace a risky parent theme before the writer sees it.

    Returns (theme to use, whether it was changed)."""
    if not theme:
        return None, False
    words = set(re.findall(r"[a-z']+", theme.lower()))
    if words & (BANNED_WORDS | EXCITING_WORDS):
        return SAFE_THEME, True
    return theme, False


def rule_check(text: str, minutes: int) -> list[str]:
    """Return a list of problems. An empty list means the story passed."""
    problems = []

    banned = find_banned(text)
    if banned:
        problems.append(f"banned words: {', '.join(banned)}")

    count = len(text.split())
    target = minutes * WORDS_PER_MINUTE
    if count < MIN_LENGTH * target:
        problems.append(f"too short: {count} words, needs at least {round(MIN_LENGTH * target)}")
    elif count > MAX_LENGTH * target:
        problems.append(f"too long: {count} words, needs at most {round(MAX_LENGTH * target)}")

    if text.count("{CHILD}") > 2:
        problems.append("the {CHILD} placeholder is used more than twice")

    if re.search(r"https?://|www\.", text):
        problems.append("the story contains a link")

    return problems