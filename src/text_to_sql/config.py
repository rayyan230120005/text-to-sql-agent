from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")


@dataclass(frozen=True)
class Settings:
    provider: str
    model: str
    database_url: str
    statement_timeout_ms: int
    max_rows: int
    max_attempts: int
    attempt_log: Path
    schema_file: Path
    benchmark_file: Path
    safety_prompts_file: Path

    @classmethod
    def from_env(cls) -> "Settings":
        root = PROJECT_ROOT
        return cls(
            provider=os.getenv("LLM_PROVIDER", "openai").strip().lower(),
            model=os.getenv("LLM_MODEL", "gpt-4o-mini").strip(),
            database_url=os.getenv(
                "DATABASE_URL",
                "postgresql://agent_reader:local_readonly_password@localhost:5433/text_to_sql",
            ),
            statement_timeout_ms=_positive_int("DATABASE_STATEMENT_TIMEOUT_MS", 5000),
            max_rows=_positive_int("MAX_ROWS", 100),
            max_attempts=_positive_int("MAX_ATTEMPTS", 3),
            attempt_log=_path_from_env("ATTEMPT_LOG", root / "logs" / "attempts.jsonl"),
            schema_file=root / "schema" / "schema.txt",
            benchmark_file=root / "benchmark" / "questions.json",
            safety_prompts_file=root / "benchmark" / "safety_prompts.json",
        )


def _positive_int(name: str, default: int) -> int:
    value = os.getenv(name, str(default)).strip()
    try:
        result = int(value)
    except ValueError as exc:
        raise ValueError(f"{name} must be a positive integer.") from exc
    if result < 1:
        raise ValueError(f"{name} must be a positive integer.")
    return result


def _path_from_env(name: str, default: Path) -> Path:
    value = os.getenv(name)
    path = Path(value) if value else default
    return path if path.is_absolute() else PROJECT_ROOT / path

