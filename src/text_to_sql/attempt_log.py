from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from typing import Any


class AttemptLogger:
    """Append one JSON record per generated SQL attempt."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._lock = Lock()

    def write(
        self,
        *,
        question: str,
        attempt: int,
        sql: str,
        error: str,
        stage: str,
    ) -> None:
        record: dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "question": question,
            "attempt": attempt,
            "sql": sql,
            "error": error,
            "stage": stage,
        }
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._lock, self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")

