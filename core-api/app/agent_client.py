import os

import httpx
from dotenv import load_dotenv

load_dotenv()


class AgentError(Exception):
    """The Agent API couldn't do the job (down, too slow, or refused)."""


class AgentClient:
    def __init__(self, base_url: str | None = None, key: str | None = None, http: httpx.Client | None = None):
        self.base_url = base_url or os.getenv("AGENT_URL", "http://127.0.0.1:8001")
        self.key = key or os.getenv("AGENT_SERVICE_KEY", "")
        # Stories take minutes on a laptop GPU, so allow a long wait for the answer.
        self.http = http or httpx.Client(timeout=httpx.Timeout(10.0, read=1800.0))

    def _post(self, path: str, body: dict) -> httpx.Response:
        try:
            res = self.http.post(f"{self.base_url}{path}", json=body, headers={"X-Service-Key": self.key})
        except httpx.HTTPError as e:
            raise AgentError(f"Story service is not reachable ({type(e).__name__})") from e
        if res.status_code >= 400:
            raise AgentError(f"Story service said {res.status_code}")
        return res

    def plan(self, choices: dict) -> dict:
        return self._post("/agent/plan", choices).json()

    def story(self, choices: dict) -> dict:
        return self._post("/agent/story", choices).json()

    def narrate(self, title: str, text: str, music_mood: str) -> tuple[bytes, float]:
        res = self._post("/agent/narrate", {"title": title, "text": text, "music_mood": music_mood})
        return res.content, float(res.headers.get("X-Duration-Seconds", 0))