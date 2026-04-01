"""CLI entry point - test the voice pipeline in the terminal.

Usage::

    python main.py    # text mode (type to chat)
"""

from __future__ import annotations

import asyncio

from core.graph import clear_session, run_turn

_SESSION_ID = "cli-test"


async def _run_text_chat() -> None:
    """REPL that accepts typed input."""
    print("\nVoice Assistant CLI - text mode")
    print("  Type 'quit' to exit, 'clear' to reset memory.\n")

    while True:
        try:
            user_input = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye!")
            break

        if not user_input:
            continue
        if user_input.lower() == "quit":
            print("Goodbye!")
            break
        if user_input.lower() == "clear":
            clear_session(_SESSION_ID)
            print("Memory cleared.\n")
            continue

        result = await run_turn(user_input, session_id=_SESSION_ID)
        print(f"Assistant: {result['response_text']}\n")


if __name__ == "__main__":
    asyncio.run(_run_text_chat())
