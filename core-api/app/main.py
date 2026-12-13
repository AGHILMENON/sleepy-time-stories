from fastapi import Depends, FastAPI, HTTPException, Response
from fastapi import Path as UrlPath
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from app.accounts import router as accounts_router
from app.adapt import apply_feedback
from app.agent_client import AgentError
from app.deps import current_parent, get_agent, get_audio, get_store
from app.models import Feedback, PlanRequest, StoryRequest

app = FastAPI(title="Sleepy Time Stories - Core API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["*"],
)

app.include_router(accounts_router)


def ask_agent(job, *args):
    """Call the Agent API. If it fails, answer 502 with a clear message."""
    try:
        return job(*args)
    except AgentError as e:
        raise HTTPException(status_code=502, detail=str(e))


def owned_plan(plan_id: str, parent: dict, store) -> dict:
    """Return the plan only if it belongs to this parent. Someone else's plan looks like 'not found'."""
    plan = store.get(plan_id)
    if plan is None or plan.get("parent_id") != parent["id"]:
        raise HTTPException(status_code=404, detail="Plan not found")
    return plan


def tell_story(choices: dict, parent: dict, agent, audio, music_mood: str | None = None) -> dict:
    """Agent writes and narrates; the Core API keeps the audio, privately, in the parent's folder."""
    story = ask_agent(agent.story, choices)
    if music_mood:                                     # the plan's choice wins (e.g. rain)
        story["music_mood"] = music_mood
    wav, seconds = ask_agent(agent.narrate, story["title"], story["text"], story["music_mood"])
    audio_id = audio.save(parent["id"], wav)
    return {**story, "audio_id": audio_id, "audio_url": f"/audio/{audio_id}", "duration_seconds": seconds}


@app.get("/healthz")
def healthz():
    return {"ok": True}


# ---------- one story ----------

@app.post("/stories")
def create_story(req: StoryRequest, parent=Depends(current_parent),
                 agent=Depends(get_agent), audio=Depends(get_audio)):
    return tell_story(req.model_dump(), parent, agent, audio)


# ---------- weekly plans ----------

@app.post("/plans")
def create_plan(req: PlanRequest, parent=Depends(current_parent),
                agent=Depends(get_agent), store=Depends(get_store)):
    plan = ask_agent(agent.plan, req.model_dump())     # the agent only sees story choices
    plan["parent_id"] = parent["id"]                   # the Core API stamps the owner
    return store.save(plan)


@app.get("/plans")
def my_plans(parent=Depends(current_parent), store=Depends(get_store)):
    return store.list_for(parent["id"])


@app.get("/plans/{plan_id}")
def read_plan(plan_id: str, parent=Depends(current_parent), store=Depends(get_store)):
    return owned_plan(plan_id, parent, store)


@app.delete("/plans/{plan_id}", status_code=204)
def delete_plan(plan_id: str, parent=Depends(current_parent),
                store=Depends(get_store), audio=Depends(get_audio)):
    plan = owned_plan(plan_id, parent, store)
    for night in plan["nights"]:
        audio.delete(parent["id"], night.get("audio_id"))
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
    agent=Depends(get_agent),
    store=Depends(get_store),
    audio=Depends(get_audio),
):
    plan = owned_plan(plan_id, parent, store)
    tonight = plan["nights"][night - 1]
    choices = {
        "age_band": plan["age_band"], "hero": plan["hero"], "place": plan["place"],
        "minutes": tonight["minutes"], "theme": tonight["beat"][:120],
        "extra_calm": tonight.get("extra_calm", False),
    }
    result = tell_story(choices, parent, agent, audio, music_mood=tonight.get("music_mood"))

    old_audio = tonight.get("audio_id")
    tonight.update(story_title=result["title"], audio_id=result["audio_id"], audio_url=result["audio_url"])
    store.save(plan)
    if old_audio:                                      # replaying a night replaces its old audio
        audio.delete(parent["id"], old_audio)
    return {**result, "night": night, "agent_note": plan["agent_note"]}


# ---------- private audio ----------

@app.get("/audio/{audio_id}")
def play_audio(audio_id: str, parent=Depends(current_parent), audio=Depends(get_audio)):
    file = audio.path(parent["id"], audio_id)
    if file is None:
        raise HTTPException(status_code=404, detail="Audio not found")
    return FileResponse(file, media_type="audio/wav")