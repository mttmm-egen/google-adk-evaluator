#!/usr/bin/env python3
"""
capture.py — batch question runner.

Reads questions.yaml, runs each question through the live agent using the
ADK Runner, and writes .test.json files to data/behavioral/ or data/content/.

Behavioral questions:
  The expected_response in questions.yaml is hand-crafted and becomes the
  ground truth. Validated with response_match_score >= 0.6.

Content questions:
  The agent's actual tool calls are captured and become the trajectory
  ground truth. Validated with tool_trajectory_avg_score >= 0.7.

Usage:
    python capture.py                        # run all questions
    python capture.py --id my_question_id   # run one question
    python capture.py --category behavioral  # run one category
    python capture.py --questions my.yaml    # alternate questions file
    python capture.py --dry-run              # preview without running
"""

import argparse
import asyncio
import importlib
import json
import pathlib
import re
import sys
import time
import uuid

import dotenv
import yaml

from utils import build_user_state, convert_keys as _convert_keys

_HERE = pathlib.Path(__file__).parent
_CONFIG_FILE = _HERE / "config.json"
_DATA_DIR = _HERE / "data"

# ─────────────────────────────────────────────────────────────────────────────
# Config  (same source as conftest.py — loaded independently so capture.py
# works both as a standalone script and inside a pytest session)
# ─────────────────────────────────────────────────────────────────────────────

def _load_config() -> dict:
    if not _CONFIG_FILE.exists():
        raise FileNotFoundError(
            f"config.json not found at {_CONFIG_FILE}\n"
            "Copy config.json.example and fill in project_src and env_file."
        )
    with open(_CONFIG_FILE, encoding="utf-8") as f:
        return json.load(f)


def _resolve(p: str) -> pathlib.Path:
    """Resolve a path from config — relative paths are anchored to this file's directory."""
    path = pathlib.Path(p)
    if not path.is_absolute():
        path = (_HERE / path).resolve()
    return path


def _bootstrap(config: dict) -> None:
    """Load env vars and add project src to sys.path."""
    env_path = _resolve(config.get("env_file", ""))
    if env_path.exists():
        dotenv.load_dotenv(env_path, override=True)
    else:
        print(f"Warning: env_file not found at {env_path} — using existing env vars")

    project_src = _resolve(config["project_src"])
    if not project_src.exists():
        print(f"Error: project_src not found: {project_src}", file=sys.stderr)
        sys.exit(1)
    if str(project_src) not in sys.path:
        sys.path.insert(0, str(project_src))


# ─────────────────────────────────────────────────────────────────────────────
# Event helpers
# ─────────────────────────────────────────────────────────────────────────────

def _serialize_content(content, *, keep_thought_signature: bool = True) -> dict:
    try:
        raw = content.model_dump(mode="json", exclude_none=True, by_alias=False)
    except Exception:
        raw = json.loads(content.model_dump_json(exclude_none=True, by_alias=False))
    return _convert_keys(raw, keep_thought_signature=keep_thought_signature)


def _event_has_function_calls(event) -> bool:
    if not event.content or not event.content.parts:
        return False
    return any(
        getattr(p, "function_call", None) or getattr(p, "function_response", None)
        for p in event.content.parts
    )


def _event_has_text(event) -> bool:
    if not event.content or not event.content.parts:
        return False
    return any(getattr(p, "text", None) for p in event.content.parts)


# ─────────────────────────────────────────────────────────────────────────────
# Session state
# ─────────────────────────────────────────────────────────────────────────────

def _build_state(user: dict) -> dict:
    return build_user_state(user.get("id", ""), user.get("email", ""), user.get("name", ""))


# ─────────────────────────────────────────────────────────────────────────────
# Core capture logic
# ─────────────────────────────────────────────────────────────────────────────

async def _run_turn(runner, user_id: str, session_id: str, prompt: str) -> tuple:
    """Run one turn. Returns (intermediate_events, final_response_dict, invocation_id)."""
    from google.genai import types as genai_types

    message = genai_types.Content(
        role="user",
        parts=[genai_types.Part(text=prompt)],
    )

    intermediate_events = []
    final_response = None
    inv_id = None

    async for event in runner.run_async(
        user_id=user_id,
        session_id=session_id,
        new_message=message,
    ):
        if not inv_id and event.invocation_id:
            inv_id = event.invocation_id
        if event.author == "user":
            continue
        if not event.content or not event.content.parts:
            continue
        if _event_has_function_calls(event):
            intermediate_events.append({
                "author": event.author,
                "content": _serialize_content(event.content, keep_thought_signature=False),
            })
        elif _event_has_text(event):
            final_response = _serialize_content(event.content, keep_thought_signature=True)

    if final_response is None:
        final_response = {"parts": [{"text": ""}], "role": "model"}

    return intermediate_events, final_response, inv_id


async def capture_question(runner, session_service, app_name: str, question: dict, config: dict) -> dict:
    user = question.get("user") or config.get("default_user", {})
    user_id = user.get("id") or "capture_user"
    state = _build_state(user)
    session_id = f"capture_{question['id']}_{uuid.uuid4().hex[:8]}"

    await session_service.create_session(
        app_name=app_name,
        user_id=user_id,
        session_id=session_id,
        state=state,
    )

    session_input = {"app_name": app_name, "user_id": user_id, "state": state}

    turns = question.get("turns") or [
        {"prompt": question["prompt"], "expected_response": question.get("expected_response")}
    ]

    category = question.get("category", "content")
    conversation = []
    ts = time.time()

    for turn in turns:
        prompt = turn["prompt"]
        expected_response_text = turn.get("expected_response")

        intermediate_events, captured_response, inv_id = await _run_turn(
            runner, user_id, session_id, prompt
        )

        # Behavioral + hand-crafted expected → use YAML text as ground truth
        # Everything else → use what the agent actually said
        if category == "behavioral" and expected_response_text:
            final_response = {
                "parts": [{"text": expected_response_text.strip()}],
                "role": "model",
            }
        else:
            final_response = captured_response

        conversation.append({
            "invocation_id": inv_id or f"capture_{uuid.uuid4().hex}",
            "user_content": {"parts": [{"text": prompt}], "role": "user"},
            "final_response": final_response,
            "intermediate_data": {"invocation_events": intermediate_events},
            "creation_timestamp": ts,
        })

    return {
        "eval_set_id": question["id"],
        "name": question["id"],
        "eval_cases": [
            {
                "eval_id": question["id"],
                "conversation": conversation,
                "session_input": session_input,
                "creation_timestamp": ts,
            }
        ],
        "creation_timestamp": ts,
    }


# ─────────────────────────────────────────────────────────────────────────────
# test_config.json bootstrap per category
# ─────────────────────────────────────────────────────────────────────────────

_CRITERIA = {
    "behavioral": {"response_match_score": 0.6},
    "content": {"tool_trajectory_avg_score": 0.7},
}


def _ensure_test_config(output_dir: pathlib.Path, category: str) -> None:
    config_path = output_dir / "test_config.json"
    if config_path.exists():
        return
    criteria = _CRITERIA.get(category, {"response_match_score": 0.4})
    with open(config_path, "w", encoding="utf-8") as f:
        json.dump({"criteria": criteria}, f, indent=2)


# ─────────────────────────────────────────────────────────────────────────────
# Agent resolution helpers
# ─────────────────────────────────────────────────────────────────────────────

def _resolve_agent_attr(module, attr_name: str | None):
    """Return the agent object from the module.

    If agent_attr is set in config, use that.  Otherwise probe common ADK
    attribute names: agent, root_agent, app.
    """
    if attr_name:
        return getattr(module, attr_name)
    for name in ("agent", "root_agent", "app"):
        if hasattr(module, name):
            return getattr(module, name)
    raise AttributeError(
        f"Could not find an agent attribute in module '{module.__name__}'. "
        "Set 'agent_attr' in config.json to the attribute that holds your Agent instance."
    )



# ─────────────────────────────────────────────────────────────────────────────
# CLI
# ─────────────────────────────────────────────────────────────────────────────

async def _main_async(args):
    questions_file = pathlib.Path(args.questions) if args.questions else _HERE / "questions.yaml"
    if not questions_file.exists():
        print(f"Error: questions file not found: {questions_file}", file=sys.stderr)
        sys.exit(1)

    with open(questions_file, encoding="utf-8") as f:
        questions_doc = yaml.safe_load(f)

    questions = questions_doc.get("questions", [])

    if args.category:
        questions = [q for q in questions if q.get("category") == args.category]
    if args.id:
        questions = [q for q in questions if q.get("id") == args.id]

    if not questions:
        print("No questions matched the given filters.")
        sys.exit(0)

    if args.dry_run:
        print(f"Dry run — {len(questions)} question(s):\n")
        for q in questions:
            turns = q.get("turns") or [{"prompt": q.get("prompt", "")}]
            label = f"({len(turns)} turns)" if len(turns) > 1 else ""
            print(f"  [{q.get('category', '?')}] {q['id']} {label}")
            for t in turns:
                print(f"        > {t['prompt'][:80]}")
        return

    config = _load_config()
    _bootstrap(config)

    agent_module_path = config.get("agent_module")
    if not agent_module_path:
        print(
            "Error: 'agent_module' is not set in config.json.\n"
            "Add the Python module path to your agent, e.g.:\n"
            '  "agent_module": "my_project.agent"',
            file=sys.stderr,
        )
        sys.exit(1)

    print("Loading agent...", flush=True)
    try:
        agent_module = importlib.import_module(agent_module_path)
    except Exception as e:
        print(f"\nError importing agent module '{agent_module_path}': {e}", file=sys.stderr)
        print(
            "\nThis usually means:\n"
            "  1. Required env vars are missing — check your .env file\n"
            "  2. A dependency is not installed in the active Python environment\n"
            "  3. project_src in config.json is wrong\n"
            "  4. agent_module path is incorrect\n",
            file=sys.stderr,
        )
        sys.exit(1)

    from google.adk.runners import Runner
    from google.adk.sessions import InMemorySessionService

    agent = _resolve_agent_attr(agent_module, config.get("agent_attr"))

    session_service = InMemorySessionService()
    runner = Runner(agent=agent, app_name=agent.name, session_service=session_service)
    app_name = runner.app_name

    print(f"Agent: {app_name}")
    print(f"Output: {_DATA_DIR}/")
    print(f"Questions: {len(questions)}\n")

    passed = 0
    failed = 0
    seen_categories: set[str] = set()

    for question in questions:
        category = question.get("category", "content")
        output_dir = _DATA_DIR / category
        output_dir.mkdir(parents=True, exist_ok=True)
        if category not in seen_categories:
            _ensure_test_config(output_dir, category)
            seen_categories.add(category)

        turns_count = len(question.get("turns") or [question.get("prompt", "")])
        label = f"[{category}] {question['id']}" + (f" ({turns_count} turns)" if turns_count > 1 else "")
        print(f"  {label} ...", end=" ", flush=True)

        try:
            eval_doc = await capture_question(runner, session_service, app_name, question, config)
            out_path = output_dir / f"{question['id']}.test.json"
            with open(out_path, "w", encoding="utf-8") as f:
                json.dump(eval_doc, f, indent=2)
            print(f"ok → data/{category}/{question['id']}.test.json")
            passed += 1
        except Exception as e:
            print(f"FAILED: {e}")
            failed += 1

    print(f"\nDone. {passed} captured, {failed} failed.")
    if failed:
        sys.exit(1)


def main():
    parser = argparse.ArgumentParser(
        description="Run questions through the live agent and capture .test.json files."
    )
    parser.add_argument("--questions", "-q", default=None,
                        help="Questions YAML file (default: questions.yaml)")
    parser.add_argument("--category", default=None, choices=["behavioral", "content"],
                        help="Only capture questions of this category")
    parser.add_argument("--id", default=None,
                        help="Only capture the question with this id")
    parser.add_argument("--dry-run", action="store_true",
                        help="Print questions that would run without calling the agent")
    args = parser.parse_args()
    asyncio.run(_main_async(args))


if __name__ == "__main__":
    main()
