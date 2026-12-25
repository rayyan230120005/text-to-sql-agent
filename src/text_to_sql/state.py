from __future__ import annotations

from typing_extensions import NotRequired, TypedDict


class AgentState(TypedDict):
    question: str
    tables: NotRequired[list[str]]
    sql: NotRequired[str]
    error: NotRequired[str]
    generation_error: NotRequired[str]
    attempts: NotRequired[int]
    rows: NotRequired[list[dict[str, object]]]
    query_executed: NotRequired[bool]
    answer: NotRequired[str]
    clarification_question: NotRequired[str]
    refusal: NotRequired[str]
    safety_blocked: NotRequired[bool]
    failure_history: NotRequired[list[dict[str, str]]]

