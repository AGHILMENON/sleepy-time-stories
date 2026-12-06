from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import ConsentRow, ParentRow, create_tables


class AccountStore:
    def __init__(self, engine):
        self.engine = engine
        create_tables(engine)

    def create(self, email: str, password_hash: str, consent_version: str) -> dict | None:
        """Create a parent with their consent record. Returns None if the email is taken."""
        with Session(self.engine) as session, session.begin():
            if session.scalar(select(ParentRow).where(ParentRow.email == email)):
                return None
            parent = ParentRow(id=uuid4().hex, email=email, password_hash=password_hash)
            parent.consents.append(ConsentRow(version=consent_version))
            session.add(parent)
            session.flush()  # sends it to the database now, so created_at is filled in
            return self._public(parent)

    def find_by_email(self, email: str) -> dict | None:
        """Used only by login and account deletion: includes the password hash."""
        with Session(self.engine) as session:
            parent = session.scalar(select(ParentRow).where(ParentRow.email == email))
            if parent is None:
                return None
            return {"id": parent.id, "email": parent.email, "password_hash": parent.password_hash}

    def get(self, parent_id: str) -> dict | None:
        with Session(self.engine) as session:
            parent = session.get(ParentRow, parent_id)
            return None if parent is None else self._public(parent)

    def delete(self, parent_id: str) -> bool:
        """Delete the parent and everything that belongs to them, in one transaction."""
        with Session(self.engine) as session, session.begin():
            parent = session.get(ParentRow, parent_id)
            if parent is None:
                return False
            session.delete(parent)  # consents, plans and nights go too (cascade)
            return True

    @staticmethod
    def _public(parent: ParentRow) -> dict:
        """What's safe to send back: never the password hash."""
        latest = parent.consents[-1] if parent.consents else None
        return {
            "id": parent.id,
            "email": parent.email,
            "created_at": parent.created_at,
            "consent_version": latest.version if latest else None,
            "consent_at": latest.accepted_at if latest else None,
        }