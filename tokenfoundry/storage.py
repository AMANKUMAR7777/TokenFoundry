import json
from datetime import datetime
from pathlib import Path
from uuid import uuid4

from .workspace import atomic_write

DEFAULTS = {
    "context": 2048,
    "output": 512,
    "temperature": 0.2,
    "keep_alive": "5m",
    "model": "",
    "workspace": "",
}
PROFILES = {"Fast": (2048, 512), "Balanced": (4096, 1024), "Long context": (8192, 2048)}


class Store:
    def __init__(self, directory):
        self.path = Path(directory) / "workspace.json"
        self.sessions = []
        self.settings = DEFAULTS.copy()
        self.metrics = {}
        self.warning = ""
        if not self.path.exists():
            return
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            saved = data["settings"]
            sessions = data["sessions"]
            metrics = data.get("metrics", {})
            if (
                not isinstance(saved, dict)
                or not isinstance(sessions, list)
                or not isinstance(metrics, dict)
            ):
                raise TypeError("Invalid workspace data")
            self.settings.update({key: value for key, value in saved.items() if key in DEFAULTS})
            self.sessions = sessions
            self.metrics = metrics
        except (OSError, ValueError, TypeError, KeyError) as error:
            backup = self.path.with_name(f"workspace-recovered-{uuid4().hex[:8]}.json")
            try:
                self.path.rename(backup)
            except OSError:
                self.path = backup
            self.warning = (
                f"Saved workspace could not be loaded. A fresh copy will be used. {error}"
            )

    def save(self):
        data = {"settings": self.settings, "sessions": self.sessions, "metrics": self.metrics}
        atomic_write(self.path, json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8"))

    def new_session(self):
        session = {
            "id": uuid4().hex,
            "title": "New session",
            "created": datetime.now().isoformat(timespec="seconds"),
            "messages": [],
        }
        self.sessions.insert(0, session)
        return session
