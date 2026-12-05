
import json
import re
import uuid
from pathlib import Path

PLAN_ID = re.compile(r"^[a-f0-9]{32}$")   # exactly 32 lowercase hex characters


class PlanStore:
    """Saves each plan as a JSON file. Replaced by Postgres in Phase 2B."""

    def __init__(self, folder: Path):
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)

    def save(self, plan: dict) -> dict:
        if "id" not in plan:
            plan["id"] = uuid.uuid4().hex             # a random id like 3f9a1c...
        path = self.folder / f"{plan['id']}.json"
        path.write_text(json.dumps(plan, indent=2), encoding="utf-8")
        return plan

    def get(self, plan_id: str) -> dict | None:
        if not PLAN_ID.match(plan_id):                # blocks tricks like "../secret"
            return None
        path = self.folder / f"{plan_id}.json"
        if not path.exists():
            return None
        return json.loads(path.read_text(encoding="utf-8"))
