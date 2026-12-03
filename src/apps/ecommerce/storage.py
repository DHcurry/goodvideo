"""Thread-safe JSON persistence for e-commerce video projects."""

from __future__ import annotations

import json
import os
import threading
from datetime import datetime, timezone
from typing import Dict, List, Optional

from .models import EcommerceProject
from ...utils import get_logger

logger = get_logger(__name__)

ECOMMERCE_DATA_DIR = os.path.join("output", "ecommerce")
PROJECTS_DB_PATH = os.path.join(ECOMMERCE_DATA_DIR, "projects.json")


class EcommerceStorage:
    """Persists EcommerceProject records to a JSON file under output/ecommerce/."""

    def __init__(self, db_path: Optional[str] = None):
        self.db_path = db_path or PROJECTS_DB_PATH
        self._lock = threading.RLock()
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        self._projects: Dict[str, EcommerceProject] = {}
        self._load()

    def _load(self) -> None:
        with self._lock:
            if not os.path.exists(self.db_path):
                self._projects = {}
                return
            try:
                with open(self.db_path, "r", encoding="utf-8") as f:
                    raw = json.load(f)
                loaded: Dict[str, EcommerceProject] = {}
                for pid, payload in raw.items():
                    try:
                        loaded[pid] = EcommerceProject.model_validate(payload)
                    except Exception as exc:
                        logger.warning("Skipping invalid ecommerce project %s: %s", pid, exc)
                self._projects = loaded
            except Exception as exc:
                logger.error("Failed to load ecommerce projects DB: %s", exc)
                self._projects = {}

    def _save(self) -> None:
        with self._lock:
            os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
            tmp_path = f"{self.db_path}.tmp"
            data = {pid: proj.model_dump(mode="json") for pid, proj in self._projects.items()}
            with open(tmp_path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            os.replace(tmp_path, self.db_path)

    def list_projects(self) -> List[EcommerceProject]:
        with self._lock:
            projects = list(self._projects.values())
            projects.sort(key=lambda p: p.updated_at, reverse=True)
            return projects

    def get_project(self, project_id: str) -> Optional[EcommerceProject]:
        with self._lock:
            proj = self._projects.get(project_id)
            return proj.model_copy(deep=True) if proj else None

    def save_project(self, project: EcommerceProject) -> EcommerceProject:
        with self._lock:
            project.updated_at = datetime.now(timezone.utc).isoformat()
            validated = EcommerceProject.model_validate(project.model_dump(mode="python"))
            self._projects[validated.id] = validated
            self._save()
            return validated.model_copy(deep=True)

    def delete_project(self, project_id: str) -> bool:
        with self._lock:
            if project_id not in self._projects:
                return False
            del self._projects[project_id]
            self._save()
            return True
