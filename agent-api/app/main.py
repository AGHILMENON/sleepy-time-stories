from functools import lru_cache
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Response
from fastapi import Path as UrlPath
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.accounts import router as accounts_router
from app.adapt import apply_feedback
from app.agent import generate_story
from app.deps import current_parent, get_store
from app.llm import OllamaLLM
from app.models import Feedback, PlanRequest, StoryRequest
from app.narrator import narrate
from app.planner import plan_week

AUDIO_DIR = Path("audio")
AUDIO_DIR.mkdir(exist_ok=True)

app = FastAPI(title="Sleepy Time Stories - Agent API")

# Let the React web page (running on another port) call this API.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["*"],
)

# Serve the finished audio files at /audio/<file>.wav
app.mount("/audio", StaticFiles(directory=AUDIO_DIR), name="audio")

# Signup, login, /me and delete-my-account live in app/accounts.py
app.include_router(accounts_router)


def get_writer():
    return OllamaLLM("qwen3:8b")


def get_reviewer():
    return OllamaLLM("qwen3:14b")


@lru_cache
def get_voice():
    from app.voice import KokoroVoice
    return KokoroVoice()              # loaded once, then reused


def make_audio_story(story: dict, voice) -> dict:
    """Narrate a finished story and add its audio details."""
    audio = narrate(voice, story, out_dir=str(AUDIO_DIR))
    return {
        **story,
        "audio_url": f"/audio/{Path(audio['audio_path']).name}",
        "duration_seconds": audio["duration_seconds"],
        "music": audio["music"],
    }


def owned_plan(plan_id: str, parent: dict, store) -> dict:
    """Return the plan only if it belongs to this parent. Someone else's plan looks like 'not found'."""
    plan = store.get(plan_id)
    if plan is None or plan.get("parent_id") != parent["id"]:
        raise HTTPException(status_code=404, detail="Plan not found")
    return plan


@app.get("/healthz")
def healthz():
    return {"ok": True}


# ---------- one story ----------

@app.post("/stories")
def create_story(
    req: StoryRequest,
    writer=Depends(get_writer),
    reviewer=Depends(get_reviewer),
    voice=Depends(get_voice),
):
    try:
        story = generate_story(writer, reviewer, req)
    except ValueError as e:
        raise HTTPException(status_code=502, detail=str(e))
    return make_audio_story(story, voice)


# ---------- weekly plans (login needed) ----------

@app.post("/plans")
def create_plan(
    req: PlanRequest,
    parent=Depends(current_parent),
    writer=Depends(get_writer),
    store=Depends(get_store),
):
    plan = plan_week(writer, req)
    plan["parent_id"] = parent["id"]                   # stamp the owner
    return store.save(plan)


@app.get("/plans")
def my_plans(parent=Depends(current_parent), store=Depends(get_store)):
    return store.list_for(parent["id"])


@app.get("/plans/{plan_id}")
def read_plan(plan_id: str, parent=Depends(current_parent), store=Depends(get_store)):
    return owned_plan(plan_id, parent, store)


@app.delete("/plans/{plan_id}", status_code=204)
def delete_plan(plan_id: str, parent=Depends(current_parent), store=Depends(get_store)):
    owned_plan(plan_id, parent, store)
    store.delete(plan_id)
    return Response(status_code=204)


@app.post("/plans/{plan_id}/feedback")
def send_feedback(plan_id: str, fb: Feedback, parent=Depends(current_parent), store=Depends(get_store)):
    plan = owned_plan(plan_id, parent, store)
    return store.save(apply_feedback(plan, fb))


@app.post("/plans/{plan_id}/nights/{night}/story")
def night_story(
    plan_id: str,
    night: int = UrlPath(ge=1, le=7),
    parent=Depends(current_parent),
    writer=Depends(get_writer),
    reviewer=Depends(get_reviewer),
    voice=Depends(get_voice),
    store=Depends(get_store),
):
    plan = owned_plan(plan_id, parent, store)

    tonight = plan["nights"][night - 1]
    req = StoryRequest(
        age_band=plan["age_band"], hero=plan["hero"], place=plan["place"],
        minutes=tonight["minutes"], theme=tonight["beat"][:120],
        extra_calm=tonight.get("extra_calm", False),
    )
    try:
        story = generate_story(writer, reviewer, req)
    except ValueError as e:
        raise HTTPException(status_code=502, detail=str(e))

    if tonight.get("music_mood"):                      # the plan's choice wins (e.g. rain)
        story["music_mood"] = tonight["music_mood"]
    result = make_audio_story(story, voice)

    tonight["story_title"] = result["title"]           # the plan remembers what was played
    tonight["audio_url"] = result["audio_url"]
    store.save(plan)
    return {**result, "night": night, "agent_note": plan["agent_note"]}