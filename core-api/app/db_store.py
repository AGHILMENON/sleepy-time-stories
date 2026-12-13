import re
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import NightRow, PlanRow, create_tables

PLAN_ID = re.compile(r"[a-f0-9]{32}")
PLAN_COLUMNS = ("title", "goal", "age_band", "hero", "place", "agent_note")
NIGHT_COLUMNS = ("beat", "minutes", "music_mood", "outcome", "extra_calm", "story_title", "audio_url")
NOT_EXTRA = PLAN_COLUMNS + ("id", "parent_id", "nights")


def valid_id(plan_id: str | None) -> bool:
    return bool(PLAN_ID.fullmatch(plan_id or ""))


class DbPlanStore:
    def __init__(self, engine):
        self.engine = engine
        create_tables(engine)

    def save(self, plan: dict) -> dict:
        plan = dict(plan)
        plan_id = plan.get("id") or uuid4().hex

        with Session(self.engine) as session, session.begin():
            row = session.get(PlanRow, plan_id)
            if row is None:
                row = PlanRow(id=plan_id)
                session.add(row)

            row.parent_id = plan.get("parent_id")
            for column in PLAN_COLUMNS:
                setattr(row, column, plan.get(column, ""))
            row.extra = {k: v for k, v in plan.items() if k not in NOT_EXTRA}

            existing = {n.night: n for n in row.nights}
            for data in plan["nights"]:
                night = existing.get(data["night"])
                if night is None:
                    night = NightRow(night=data["night"])
                    row.nights.append(night)
                for column in NIGHT_COLUMNS:
                    default = False if column == "extra_calm" else None
                    setattr(night, column, data.get(column, default))
                night.extra = {k: v for k, v in data.items() if k not in NIGHT_COLUMNS + ("night",)}

        plan["id"] = plan_id
        return plan

    def get(self, plan_id: str) -> dict | None:
        if not valid_id(plan_id):
            return None  # blocks junk like "../../secrets"
        with Session(self.engine) as session:
            row = session.get(PlanRow, plan_id)
            return None if row is None else self._to_dict(row)

    def list_for(self, parent_id: str) -> list[dict]:
        """A short summary of one parent's plans, newest first."""
        with Session(self.engine) as session:
            rows = session.scalars(
                select(PlanRow)
                .where(PlanRow.parent_id == parent_id)
                .order_by(PlanRow.created_at.desc())
            ).all()
            return [
                {"id": r.id, "title": r.title, "goal": r.goal, "created_at": r.created_at,
                 "nights_done": sum(1 for n in r.nights if n.outcome)}
                for r in rows
            ]

    def delete(self, plan_id: str) -> bool:
        if not valid_id(plan_id):
            return False
        with Session(self.engine) as session, session.begin():
            row = session.get(PlanRow, plan_id)
            if row is None:
                return False
            session.delete(row)  # its nights go too (cascade)
            return True

    @staticmethod
    def _to_dict(row: PlanRow) -> dict:
        return {
            "id": row.id,
            "parent_id": row.parent_id,
            **{column: getattr(row, column) for column in PLAN_COLUMNS},
            **row.extra,
            "nights": [
                {"night": n.night, **{c: getattr(n, c) for c in NIGHT_COLUMNS}, **n.extra}
                for n in row.nights
            ],
        }