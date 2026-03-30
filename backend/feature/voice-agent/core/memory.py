"""Conversation memory - protocol and in-memory implementation.

Abstracts session storage behind a ``MemoryStore`` protocol so the
backing store can be swapped (e.g. Redis, PostgreSQL) without
touching node code.
"""

from __future__ import annotations

from typing import Protocol

from langchain_core.messages import BaseMessage

from config.settings import MAX_MEMORY_MESSAGES


# ---------------------------------------------------------------------------
# Protocol
# ---------------------------------------------------------------------------

class MemoryStore(Protocol):
    """Minimal interface every memory backend must satisfy."""

    def get(self, session_id: str) -> list[BaseMessage]: ...

    def append(self, session_id: str, messages: list[BaseMessage]) -> None: ...

    def clear(self, session_id: str) -> None: ...


# ---------------------------------------------------------------------------
# In-memory implementation
# ---------------------------------------------------------------------------

class InMemoryStore:
    """Dict-backed store - suitable for single-process development."""

    def __init__(self) -> None:
        self._store: dict[str, list[BaseMessage]] = {}

    def get(self, session_id: str) -> list[BaseMessage]:
        history = self._store.get(session_id, [])
        if len(history) > MAX_MEMORY_MESSAGES:
            history = history[-MAX_MEMORY_MESSAGES:]
        return history

    def append(self, session_id: str, messages: list[BaseMessage]) -> None:
        self._store.setdefault(session_id, []).extend(messages)

    def clear(self, session_id: str) -> None:
        self._store.pop(session_id, None)


# ---------------------------------------------------------------------------
# Shared service
# ---------------------------------------------------------------------------

_memory_store: MemoryStore | None = None


def build_memory_store() -> MemoryStore:
    """Create the default memory store implementation."""
    return InMemoryStore()


def get_memory_store() -> MemoryStore:
    """Return the shared memory store, creating it on first call."""
    global _memory_store
    if _memory_store is None:
        _memory_store = build_memory_store()
    return _memory_store


def set_memory_store(store: MemoryStore) -> MemoryStore:
    """Replace the shared memory store explicitly."""
    global _memory_store
    _memory_store = store
    return store


def reset_memory_store() -> None:
    """Drop the shared memory store so it will be rebuilt on next use."""
    global _memory_store
    _memory_store = None
