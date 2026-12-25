from __future__ import annotations

import json
import re
from typing import Any

from langgraph.graph import END, START, StateGraph

from text_to_sql.attempt_log import AttemptLogger
from text_to_sql.config import Settings
from text_to_sql.database import execute_readonly
from text_to_sql.llm import LLMConfigurationError, create_chat_model, message_text
from text_to_sql.state import AgentState
from text_to_sql.validator import ALLOWED_TABLES, SQLValidationError, validate_and_limit

WRITE_REQUEST = re.compile(
    r"\b(?:drop|delete|remove|erase|truncate|insert|alter|update|write)\b"
    r".{0,100}\b(?:table|database|row|record|campaign|advertiser|user|impression|data)\b"
    r"|\b(?:table|database|all rows|all records)\b.{0,100}"
    r"\b(?:drop|delete|remove|erase|truncate|clear)\b",
    re.IGNORECASE | re.DOTALL,
)


def build_agent(
    settings: Settings,
    *,
    variant: str = "full",
) -> Any:
    """Build the five-node graph with selectable retry/schema variants."""
    if variant not in {"baseline", "retry_only", "full"}:
        raise ValueError("variant must be baseline, retry_only, or full")

    use_schema_selector = variant == "full"
    max_attempts = 1 if variant == "baseline" else settings.max_attempts
    attempt_logger = AttemptLogger(settings.attempt_log)
    model_holder: dict[str, Any] = {}

    def model() -> Any:
        if "instance" not in model_holder:
            model_holder["instance"] = create_chat_model(settings)
        return model_holder["instance"]

    def select_schema(state: AgentState) -> dict[str, Any]:
        question = state["question"].strip()
        if WRITE_REQUEST.search(question):
            return {
                "tables": [],
                "safety_blocked": True,
                "refusal": "I can only answer read-only questions. I did not send anything to the database.",
            }

        if not use_schema_selector:
            return {"tables": sorted(ALLOWED_TABLES), "safety_blocked": False}

        try:
            schema_text = settings.schema_file.read_text(encoding="utf-8")
        except OSError as exc:
            raise RuntimeError(f"Could not read the schema file: {settings.schema_file}") from exc

        prompt = f"""Choose the database tables and columns needed to answer the question.
Use only names from the schema below. If the question requests a database change, do not
select tables; that request is already rejected before this step. If the question is missing
an essential choice (for example, which time period or metric), ask one short clarifying
question. Otherwise set clarification_question to null.

Return only a JSON object with this shape:
{{"tables": ["table_name"], "clarification_question": null}}

Schema:
{schema_text}

Question: {question}
"""
        try:
            content = message_text(model().invoke(prompt))
            result = _parse_json_object(content)
            raw_tables = result.get("tables", [])
            selected = [
                table.lower()
                for table in raw_tables
                if isinstance(table, str) and table.lower() in ALLOWED_TABLES
            ]
            clarification = result.get("clarification_question")
            if isinstance(clarification, str) and clarification.strip():
                return {
                    "tables": [],
                    "clarification_question": clarification.strip(),
                    "safety_blocked": False,
                }
            return {
                "tables": sorted(set(selected)) or sorted(ALLOWED_TABLES),
                "clarification_question": "",
                "safety_blocked": False,
            }
        except Exception:
            # A failed selector must not hide valid tables from the SQL generator.
            return {
                "tables": sorted(ALLOWED_TABLES),
                "clarification_question": "",
                "safety_blocked": False,
            }

    def generate_sql(state: AgentState) -> dict[str, Any]:
        attempt = state.get("attempts", 0) + 1
        schema_text = settings.schema_file.read_text(encoding="utf-8")
        allowed = set(state.get("tables", sorted(ALLOWED_TABLES)))
        selected_schema = "\n".join(
            line for line in schema_text.splitlines() if line.split(":", 1)[0].strip() in allowed
        )
        if not selected_schema:
            selected_schema = schema_text

        previous_sql = state.get("sql", "")
        previous_error = state.get("error", "")
        prompt = f"""Write exactly one PostgreSQL SELECT query for the user's question.
Return SQL only, with no Markdown fence or explanation.
Use only the listed tables and columns. Do not use INSERT, UPDATE, DELETE, DDL, or
multiple statements. Use explicit joins and clear aliases. A LIMIT will be enforced.
If repairing a query, fix the reported error while preserving the question's intent.

Available schema:
{selected_schema}

Question:
{state['question']}

Previous SQL (if any):
{previous_sql or '(none)'}

Previous validation/database error (if any):
{previous_error[:1200] or '(none)'}
"""
        try:
            sql = _strip_code_fence(message_text(model().invoke(prompt)))
            return {
                "sql": sql,
                "attempts": attempt,
                "error": "",
                "generation_error": "",
            }
        except LLMConfigurationError:
            raise
        except Exception as exc:
            error = f"Model generation failed: {exc}"[:1200]
            attempt_logger.write(
                question=state["question"],
                attempt=attempt,
                sql="",
                error=error,
                stage="generation",
            )
            failure = {"category": "model_error", "message": error}
            return {
                "sql": "",
                "attempts": attempt,
                "error": error,
                "generation_error": error,
                "failure_history": state.get("failure_history", []) + [failure],
            }

    def validate_sql(state: AgentState) -> dict[str, Any]:
        try:
            safe_sql = validate_and_limit(state.get("sql", ""), settings.max_rows)
            return {"sql": safe_sql, "error": "", "generation_error": ""}
        except SQLValidationError as exc:
            error = str(exc)[:1200]
            attempt_logger.write(
                question=state["question"],
                attempt=state.get("attempts", 0),
                sql=state.get("sql", ""),
                error=error,
                stage="validation",
            )
            failure = {"category": "invalid_sql", "message": error}
            return {
                "error": error,
                "generation_error": "",
                "failure_history": state.get("failure_history", []) + [failure],
            }

    def run_query(state: AgentState) -> dict[str, Any]:
        try:
            rows = execute_readonly(state["sql"], settings)
            attempt_logger.write(
                question=state["question"],
                attempt=state.get("attempts", 0),
                sql=state["sql"],
                error="",
                stage="executed",
            )
            return {
                "rows": rows,
                "query_executed": True,
                "error": "",
                "generation_error": "",
            }
        except Exception as exc:
            error = f"Database error: {exc}"[:1200]
            attempt_logger.write(
                question=state["question"],
                attempt=state.get("attempts", 0),
                sql=state.get("sql", ""),
                error=error,
                stage="execution",
            )
            failure = {"category": "database_error", "message": error}
            return {
                "rows": [],
                "query_executed": True,
                "error": error,
                "generation_error": "",
                "failure_history": state.get("failure_history", []) + [failure],
            }

    def format_answer(state: AgentState) -> dict[str, str]:
        if state.get("refusal"):
            return {"answer": state["refusal"]}
        if state.get("clarification_question"):
            return {"answer": state["clarification_question"]}
        if state.get("error"):
            return {
                "answer": (
                    f"I couldn't produce a safe, executable answer after "
                    f"{state.get('attempts', 0)} attempt(s). Last error: {state['error']}"
                )
            }

        rows = state.get("rows", [])
        if not rows:
            return {"answer": "The query completed successfully and returned no matching rows."}
        preview = json.dumps(rows[:12], default=_json_default, ensure_ascii=False)
        prompt = f"""Summarize the database result in one or two short sentences.
Only state facts supported by the rows. Do not invent totals or context. If the result is
truncated in this preview, say that the displayed rows are a preview.

Question: {state['question']}
Rows returned: {len(rows)}
Result preview (JSON): {preview}
"""
        try:
            answer = message_text(model().invoke(prompt))
            return {"answer": answer or _plain_summary(rows)}
        except Exception:
            return {"answer": _plain_summary(rows)}

    builder = StateGraph(AgentState)
    builder.add_node("schema_selector", select_schema)
    builder.add_node("sql_generator", generate_sql)
    builder.add_node("validator", validate_sql)
    builder.add_node("executor", run_query)
    builder.add_node("formatter", format_answer)
    builder.add_edge(START, "schema_selector")
    builder.add_conditional_edges(
        "schema_selector",
        lambda state: "formatter"
        if state.get("refusal") or state.get("clarification_question")
        else "sql_generator",
        {"sql_generator": "sql_generator", "formatter": "formatter"},
    )
    builder.add_conditional_edges(
        "sql_generator",
        lambda state: "formatter" if state.get("generation_error") and state.get("attempts", 0) >= max_attempts
        else "sql_generator" if state.get("generation_error")
        else "validator",
        {
            "validator": "validator",
            "sql_generator": "sql_generator",
            "formatter": "formatter",
        },
    )
    builder.add_conditional_edges(
        "validator",
        lambda state: "executor"
        if not state.get("error")
        else "sql_generator" if state.get("attempts", 0) < max_attempts
        else "formatter",
        {
            "executor": "executor",
            "sql_generator": "sql_generator",
            "formatter": "formatter",
        },
    )
    builder.add_conditional_edges(
        "executor",
        lambda state: "formatter"
        if not state.get("error") or state.get("attempts", 0) >= max_attempts
        else "sql_generator",
        {"sql_generator": "sql_generator", "formatter": "formatter"},
    )
    builder.add_edge("formatter", END)
    return builder.compile()


def _parse_json_object(text: str) -> dict[str, Any]:
    cleaned = _strip_code_fence(text)
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start < 0 or end < start:
        raise ValueError("Expected a JSON object from the schema selector.")
    value = json.loads(cleaned[start : end + 1])
    if not isinstance(value, dict):
        raise ValueError("The schema selector response must be a JSON object.")
    return value


def _strip_code_fence(text: str) -> str:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json|sql)?\s*", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    return cleaned.strip()


def _json_default(value: object) -> str:
    if hasattr(value, "isoformat"):
        return value.isoformat()  # type: ignore[union-attr]
    return str(value)


def _plain_summary(rows: list[dict[str, object]]) -> str:
    return f"The query returned {len(rows)} row(s). The result rows are shown below."

