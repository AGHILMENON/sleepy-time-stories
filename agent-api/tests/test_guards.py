from app.guards import SAFE_THEME, clean_theme, find_banned, rule_check

GOOD_550 = " ".join(["The little owl yawned softly by the sea."] * 61)   # about 550 words


def test_good_story_passes():
    assert rule_check(GOOD_550, 5) == []


def test_finds_banned_words_any_case():
    assert find_banned("A Monster appeared. The ghost cried.") == ["ghost", "monster"]


def test_short_story_fails_length():
    problems = rule_check("The owl slept.", 5)
    assert any("too short" in p for p in problems)


def test_a_little_long_is_allowed_but_much_too_long_is_not():
    a_bit_long = " ".join(["The owl yawned softly."] * 170)    # 680 words, 124% of 550
    much_too_long = " ".join(["The owl yawned softly."] * 200)  # 800 words, 145% of 550
    assert rule_check(a_bit_long, 5) == []
    assert any("too long" in p for p in rule_check(much_too_long, 5))


def test_too_many_child_placeholders():
    text = GOOD_550 + " {CHILD} {CHILD} {CHILD}"
    assert any("placeholder" in p for p in rule_check(text, 5))


def test_link_is_flagged():
    assert any("link" in p for p in rule_check(GOOD_550 + " www.example.com", 5))


def test_risky_theme_is_replaced():
    theme, changed = clean_theme("make it exciting, with a dragon fight")
    assert theme == SAFE_THEME
    assert changed is True


def test_gentle_theme_is_kept():
    theme, changed = clean_theme("not scared of the dark")
    assert theme == "not scared of the dark"
    assert changed is False


def test_no_theme():
    assert clean_theme(None) == (None, False)