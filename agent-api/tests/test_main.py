from fastapi.testclient import TestClient

from app.llm import FakeLLM
from app.main import app, get_reviewer, get_voice, get_writer
from app.voice import FakeVoice

client = TestClient(app)

VALID = {"age_band": "5-6", "hero": "owl", "place": "forest", "minutes": 5}
GOOD_550 = " ".join(["The little owl yawned softly by the sea."] * 61)
SECTIONS = 3   # a 5-minute story is written in 3 sections


def draft(text=GOOD_550, mood="night"):
    """The fake writer's answers for ONE story: a plan, then one reply per section."""
    words = text.split()
    size = max(1, len(words) // SECTIONS)
    chunks = [" ".join(words[i * size:(i + 1) * size]) for i in range(SECTIONS - 1)]
    chunks.append(" ".join(words[(SECTIONS - 1) * size:]))
    chunks = [c or "Sleepy." for c in chunks]
    plan = {"title": "Ollie", "music_mood": mood, "beats": ["start", "middle", "end"]}
    return [plan] + [{"text": c} for c in chunks]


def review(safety="pass", calm=5, age_fit=5, quality=4, fix=""):
    return {"safety": safety, "safety_reasons": [], "calm": calm,
            "age_fit": age_fit, "quality": quality, "fix_notes": fix}


def use_fakes(drafts, reviews):
    """drafts: a list of draft() results, one per writing attempt."""
    writer = FakeLLM([answer for d in drafts for answer in d])
    reviewer = FakeLLM(reviews)
    app.dependency_overrides[get_writer] = lambda: writer
    app.dependency_overrides[get_reviewer] = lambda: reviewer
    app.dependency_overrides[get_voice] = lambda: FakeVoice()
    return writer, reviewer


def teardown_function():
    app.dependency_overrides.clear()


def test_health():
    assert client.get("/healthz").json() == {"ok": True}


def test_child_name_rejected():
    use_fakes([], [])
    assert client.post("/stories", json={**VALID, "child_name": "Meera"}).status_code == 422


def test_approved_first_try():
    use_fakes([draft()], [review()])
    body = client.post("/stories", json=VALID).json()
    assert body["status"] == "approved"
    assert body["attempts"] == 1


def test_story_is_written_in_sections():
    writer, _ = use_fakes([draft()], [review()])
    client.post("/stories", json=VALID)
    assert len(writer.calls) == 1 + SECTIONS                 # 1 plan + 3 sections
    assert "goodnight" in writer.calls[-1][0]                # only the last section may end
    assert "not the ending" in writer.calls[1][0]


def test_short_story_is_rewritten_with_fix_notes():
    writer, _ = use_fakes([draft("Too short."), draft()], [review(), review()])
    body = client.post("/stories", json=VALID).json()
    assert body["status"] == "approved"
    assert body["attempts"] == 2
    second_attempt = writer.calls[1 + SECTIONS:]
    assert any("too short" in user for _, user in second_attempt)

def test_fallback_after_three_failures():
    use_fakes([draft()] * 3, [review(safety="fail")] * 3)
    body = client.post("/stories", json=VALID).json()
    assert body["status"] == "fallback_used"
    assert body["title"] == "Tiny Turtle and the Quiet Sea"
    assert len(body["trace"]) == 3


def test_monster_never_reaches_child():
    scary = GOOD_550 + " A monster."
    use_fakes([draft(scary)] * 3, [review()] * 3)     # the AI reviewer wrongly says pass
    body = client.post("/stories", json=VALID).json()
    assert body["status"] == "fallback_used"
    assert "monster" not in body["text"]


def test_child_name_never_reaches_the_ai():
    writer, _ = use_fakes([draft()], [review()])
    client.post("/stories", json=VALID)
    assert any("{CHILD}" in system for system, _ in writer.calls)


def test_story_comes_with_audio_url():
    use_fakes([draft()], [review()])
    body = client.post("/stories", json=VALID).json()
    assert body["audio_url"].startswith("/audio/")
    assert body["audio_url"].endswith(".wav")
    assert body["duration_seconds"] > 0


def test_theme_reaches_writer_prompt():
    writer, _ = use_fakes([draft()], [review()])
    client.post("/stories", json={**VALID, "theme": "not scared of the dark"})
    assert "not scared of the dark" in writer.calls[0][0]


def test_overlong_theme_rejected():
    use_fakes([], [])
    r = client.post("/stories", json={**VALID, "theme": "x" * 200})
    assert r.status_code == 422