#!/usr/bin/env python3
"""
convert.py — standalone session → eval converter for agent-eval.

Converts a Google ADK session export (from the UI's "Export" button) into one
or more .test.json files that AgentEvaluator can run directly.

Each conversation turn (invocationId) becomes its own eval case so behaviors
can be tested and failed independently.

Drop session exports into the sessions/ folder, then run:

    python convert.py sessions/session-<uuid>.json

Options:
    --output-dir DIR    Directory to write .test.json files (default: data/)
    --eval-set-id ID    eval_set_id / filename prefix (default: session filename stem)
    --single-file       Write all turns into one .test.json instead of one per turn
    --user-id ID        Override user_id in session_input state
    --user-email EMAIL  Override user_email in session_input state
    --user-name NAME    Override user_name in session_input state

Examples:
    python convert.py sessions/session-abc.json \\
        --eval-set-id my_scenario \\
        --user-email testuser@example.com --user-name "Test User"

    python convert.py sessions/session-abc.json --single-file --eval-set-id benefits
"""

import argparse
import json
import pathlib
import sys
import time
from collections import defaultdict

from utils import build_user_state, convert_keys as _convert_keys


# ---------------------------------------------------------------------------
# Core conversion logic
# ---------------------------------------------------------------------------


def _has_part_type(parts: list, *keys: str) -> bool:
    return any(k in p for p in parts for k in keys)


def _is_text_response(event: dict) -> bool:
    content = event.get("content") or {}
    parts = content.get("parts", [])
    return (
        bool(parts)
        and _has_part_type(parts, "text")
        and not _has_part_type(parts, "functionCall", "functionResponse")
    )


def _is_intermediate(event: dict) -> bool:
    content = event.get("content") or {}
    parts = content.get("parts", [])
    return _has_part_type(parts, "functionCall", "functionResponse")


def _build_session_input(
    session: dict,
    user_id_override: str | None,
    user_email_override: str | None,
    user_name_override: str | None,
) -> dict:
    raw_state = session.get("state", {})

    user_id = user_id_override or raw_state.get("user_id", "")
    user_email = user_email_override or raw_state.get("user_email", "")
    user_name = user_name_override or raw_state.get("user_name", "")
    state = build_user_state(user_id, user_email, user_name)

    return {
        "app_name": session.get("appName", "agent"),
        "user_id": session.get("userId", "user"),
        "state": state,
    }


def convert_session(
    session: dict,
    *,
    eval_set_id: str = "session_import",
    user_id_override: str | None = None,
    user_email_override: str | None = None,
    user_name_override: str | None = None,
) -> list[dict]:
    """
    Convert a session export to a list of eval case dicts.
    Each invocation becomes one eval case with a single-turn conversation.
    """
    session_input = _build_session_input(
        session, user_id_override, user_email_override, user_name_override
    )

    invocation_order: list[str] = []
    invocation_events: dict[str, list[dict]] = defaultdict(list)

    for event in session.get("events", []):
        inv_id = event.get("invocationId")
        if not inv_id:
            continue
        if inv_id not in invocation_events:
            invocation_order.append(inv_id)
        invocation_events[inv_id].append(event)

    eval_cases = []

    for case_num, inv_id in enumerate(invocation_order, start=1):
        events = invocation_events[inv_id]

        user_event = next(
            (e for e in events if e.get("author") == "user" and e.get("content")),
            None,
        )
        if not user_event:
            continue

        user_content = {**user_event["content"], "role": "user"}

        intermediate = []
        for event in events:
            if event.get("author") == "user":
                continue
            if not _is_intermediate(event):
                continue
            content = event.get("content", {})
            intermediate.append({
                "author": event.get("author", ""),
                "content": _convert_keys(content, keep_thought_signature=False),
            })

        final_response = None
        for event in reversed(events):
            if event.get("author") == "user":
                continue
            if _is_text_response(event):
                final_response = _convert_keys(
                    event["content"], keep_thought_signature=True
                )
                break

        if not final_response:
            final_response = {"parts": [{"text": ""}], "role": "model"}

        ts = user_event.get("timestamp", time.time())

        eval_cases.append({
            "eval_set_id": eval_set_id,
            "name": eval_set_id,
            "eval_cases": [
                {
                    "eval_id": f"case_{case_num:02d}",
                    "conversation": [
                        {
                            "invocation_id": inv_id,
                            "user_content": user_content,
                            "final_response": final_response,
                            "intermediate_data": {
                                "invocation_events": intermediate,
                            },
                            "creation_timestamp": ts,
                        }
                    ],
                    "session_input": session_input,
                    "creation_timestamp": ts,
                }
            ],
            "creation_timestamp": ts,
        })

    return eval_cases


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

_HERE = pathlib.Path(__file__).parent


def main():
    parser = argparse.ArgumentParser(
        description="Convert an ADK session export to AgentEvaluator .test.json files."
    )
    parser.add_argument(
        "session_file",
        help="Path to session export JSON (e.g. sessions/session-abc.json)",
    )
    parser.add_argument(
        "--output-dir",
        default=str(_HERE / "data"),
        help="Directory to write output files (default: data/)",
    )
    parser.add_argument(
        "--eval-set-id",
        default=None,
        help="eval_set_id / filename prefix (default: session filename stem)",
    )
    parser.add_argument(
        "--single-file",
        action="store_true",
        help="Write all cases to one .test.json instead of one file per turn",
    )
    parser.add_argument("--user-id", default=None, help="Override user_id in state")
    parser.add_argument("--user-email", default=None, help="Override user_email in state")
    parser.add_argument("--user-name", default=None, help="Override user_name in state")
    args = parser.parse_args()

    session_path = pathlib.Path(args.session_file)
    if not session_path.exists():
        print(f"Error: file not found: {session_path}", file=sys.stderr)
        sys.exit(1)

    with open(session_path, encoding="utf-8") as f:
        session = json.load(f)

    eval_set_id = args.eval_set_id or session_path.stem
    output_dir = pathlib.Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    eval_cases = convert_session(
        session,
        eval_set_id=eval_set_id,
        user_id_override=args.user_id,
        user_email_override=args.user_email,
        user_name_override=args.user_name,
    )

    if not eval_cases:
        print("No conversation turns found in session.", file=sys.stderr)
        sys.exit(1)

    if args.single_file:
        merged = {
            "eval_set_id": eval_set_id,
            "name": eval_set_id,
            "eval_cases": [case["eval_cases"][0] for case in eval_cases],
            "creation_timestamp": eval_cases[0]["creation_timestamp"],
        }
        out_path = output_dir / f"{eval_set_id}.test.json"
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(merged, f, indent=2)
        print(f"Written: {out_path}  ({len(merged['eval_cases'])} cases)")
    else:
        for i, case in enumerate(eval_cases, start=1):
            out_path = output_dir / f"{eval_set_id}-turn-{i:02d}.test.json"
            with open(out_path, "w", encoding="utf-8") as f:
                json.dump(case, f, indent=2)
            user_text = (
                case["eval_cases"][0]["conversation"][0]["user_content"]
                .get("parts", [{}])[0]
                .get("text", "")[:60]
            )
            print(f"Written: {out_path}  — \"{user_text}\"")

    print(f"\nDone. {len(eval_cases)} eval case(s) written to {output_dir}/")


if __name__ == "__main__":
    main()
