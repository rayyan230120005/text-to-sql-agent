from __future__ import annotations

import argparse
import json
import sys
from typing import Any

from text_to_sql.config import Settings
from text_to_sql.graph import build_agent


def main() -> None:
    parser = argparse.ArgumentParser(description="Ask read-only questions about the sample ad database.")
    parser.add_argument("question", nargs="*", help="A question about advertisers, campaigns, users, or impressions.")
    parser.add_argument(
        "--variant",
        choices=("baseline", "retry_only", "full"),
        default="full",
        help="Evaluation graph variant (default: full).",
    )
    args = parser.parse_args()
    settings = Settings.from_env()

    try:
        agent = build_agent(settings, variant=args.variant)
        if args.question:
            _answer(agent, " ".join(args.question))
            return
        _interactive(agent)
    except (RuntimeError, ValueError, OSError) as exc:
        print(f"Setup error: {exc}", file=sys.stderr)
        raise SystemExit(2) from exc


def _interactive(agent: Any) -> None:
    print("Text-to-SQL sample agent. Ask a question, or type 'quit' to exit.")
    while True:
        try:
            question = input("\nQuestion> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return
        if question.lower() in {"quit", "exit", "q"}:
            return
        if question:
            _answer(agent, question)


def _answer(agent: Any, question: str) -> None:
    result = agent.invoke({"question": question, "attempts": 0, "rows": [], "failure_history": []})
    print(f"\nAnswer: {result.get('answer', '')}")
    print(f"\nSQL used: {result.get('sql') or '(not run)'}")
    rows = result.get("rows", [])
    if rows:
        print(f"\nRows shown ({len(rows)}):")
        print(json.dumps(rows, indent=2, default=_json_default, ensure_ascii=False))
    if result.get("failure_history"):
        categories = ", ".join(item.get("category", "unknown") for item in result["failure_history"])
        print(f"\nAttempt failures: {categories}")


def _json_default(value: object) -> str:
    if hasattr(value, "isoformat"):
        return value.isoformat()  # type: ignore[union-attr]
    return str(value)

