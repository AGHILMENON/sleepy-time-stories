import re
import shutil
from pathlib import Path
from uuid import uuid4

HEX32 = re.compile(r"[a-f0-9]{32}")


def _valid(value: str | None) -> bool:
    return bool(HEX32.fullmatch(value or ""))


class AudioStore:
    """Each parent gets their own folder: audio/<parent_id>/<audio_id>.wav"""

    def __init__(self, folder: Path):
        self.folder = Path(folder)

    def save(self, parent_id: str, wav: bytes) -> str:
        if not _valid(parent_id):
            raise ValueError("bad parent id")
        audio_id = uuid4().hex                       # random, unguessable, never clashes
        target = self.folder / parent_id
        target.mkdir(parents=True, exist_ok=True)
        (target / f"{audio_id}.wav").write_bytes(wav)
        return audio_id

    def path(self, parent_id: str, audio_id: str | None) -> Path | None:
        """Only finds audio inside THIS parent's folder."""
        if not (_valid(parent_id) and _valid(audio_id)):
            return None
        file = self.folder / parent_id / f"{audio_id}.wav"
        return file if file.is_file() else None

    def delete(self, parent_id: str, audio_id: str | None) -> None:
        file = self.path(parent_id, audio_id)
        if file:
            file.unlink()

    def delete_all(self, parent_id: str) -> None:
        if _valid(parent_id):
            shutil.rmtree(self.folder / parent_id, ignore_errors=True)