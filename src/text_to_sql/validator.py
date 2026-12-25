from __future__ import annotations

import sqlglot
from sqlglot import exp
from sqlglot.errors import ParseError

ALLOWED_TABLES = frozenset({"advertisers", "campaigns", "users", "impressions"})
ALLOWED_ROOTS = frozenset({"select", "union", "intersect", "except"})
WRITE_NODE_KEYS = frozenset(
    {
        "alter",
        "command",
        "copy",
        "create",
        "delete",
        "drop",
        "grant",
        "insert",
        "merge",
        "revoke",
        "set",
        "transaction",
        "truncate_table",
        "update",
        "use",
    }
)
DENIED_FUNCTIONS = frozenset(
    {
        "dblink",
        "lo_export",
        "lo_import",
        "nextval",
        "pg_advisory_lock",
        "pg_cancel_backend",
        "pg_notify",
        "pg_read_file",
        "pg_reload_conf",
        "pg_sleep",
        "pg_terminate_backend",
        "pg_write_file",
        "set_config",
        "setval",
    }
)
DENIED_FUNCTION_KEYS = frozenset({"nextvaluefor"})


class SQLValidationError(ValueError):
    """Raised when a generated query is outside the read-only SQL policy."""


def validate_and_limit(sql: str, max_rows: int) -> str:
    if not sql or not sql.strip():
        raise SQLValidationError("The generator returned an empty SQL query.")

    try:
        statements = sqlglot.parse(sql, read="postgres")
    except ParseError as exc:
        raise SQLValidationError(f"SQL could not be parsed: {exc}") from exc

    if len(statements) != 1 or statements[0] is None:
        raise SQLValidationError("Only one SQL statement is allowed per attempt.")

    query = statements[0]
    if query.key not in ALLOWED_ROOTS:
        raise SQLValidationError("Only a read-only SELECT query is allowed.")

    if any(node.key in WRITE_NODE_KEYS for node in query.walk()):
        raise SQLValidationError("The query contains a write or administrative SQL operation.")

    for node in query.walk():
        if node.key == "select" and (
            node.args.get("into") or node.args.get("locks") or node.args.get("lock")
        ):
            raise SQLValidationError("SELECT INTO and row-locking SELECT queries are not allowed.")
        if not isinstance(node, exp.Func):
            continue
        function_name = getattr(node, "name", "") or ""
        if function_name.lower() in DENIED_FUNCTIONS or node.key in DENIED_FUNCTION_KEYS:
            raise SQLValidationError(
                f"Function '{function_name}' is not allowed in generated queries."
            )

    cte_names = {
        cte.alias_or_name.lower()
        for cte in query.find_all(exp.CTE)
        if cte.alias_or_name
    }
    for table in query.find_all(exp.Table):
        table_name = table.name.lower()
        schema_name = (table.db or "").lower()
        catalog_name = (table.catalog or "").lower()
        if catalog_name or (schema_name and schema_name != "public"):
            raise SQLValidationError("Only tables in the public schema are allowed.")
        if table_name not in ALLOWED_TABLES and table_name not in cte_names:
            raise SQLValidationError(
                f"Table '{table.name}' is not in the approved schema allowlist."
            )

    limit = query.args.get("limit")
    if limit is None or not _has_safe_limit(limit, max_rows):
        query.set("limit", exp.Limit(expression=exp.Literal.number(max_rows)))

    return query.sql(dialect="postgres")


def _has_safe_limit(limit: exp.Expression, max_rows: int) -> bool:
    expression = limit.args.get("expression")
    if not isinstance(expression, exp.Literal) or expression.is_string:
        return False
    try:
        value = int(expression.this)
    except (TypeError, ValueError):
        return False
    return 0 <= value <= max_rows

