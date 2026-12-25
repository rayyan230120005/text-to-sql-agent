from __future__ import annotations

from urllib.parse import urlparse

import psycopg
from psycopg.rows import dict_row

from text_to_sql.config import Settings


def execute_readonly(sql: str, settings: Settings) -> list[dict[str, object]]:
    """Run one already-validated query with transaction and server time limits."""
    username = urlparse(settings.database_url).username
    if username != "agent_reader":
        raise RuntimeError(
            "DATABASE_URL must use the 'agent_reader' role. Do not run the app as a database owner."
        )

    with psycopg.connect(
        settings.database_url,
        connect_timeout=5,
        row_factory=dict_row,
    ) as connection:
        with connection.transaction():
            connection.execute("SET TRANSACTION READ ONLY")
            connection.execute(
                "SELECT set_config('statement_timeout', %s, true)",
                (f"{settings.statement_timeout_ms}ms",),
            )
            cursor = connection.execute(sql)
            return [dict(row) for row in cursor.fetchall()]

