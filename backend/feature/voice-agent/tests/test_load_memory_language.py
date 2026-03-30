"""Tests for language-aware system prompt injection in load_memory."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from core.graph.nodes.load_memory import load_memory


@pytest.fixture
def mock_memory_store():
    store = MagicMock()
    store.get.return_value = []
    return store


def test_english_prompt_has_english_instruction(mock_memory_store):
    with patch("core.graph.nodes.load_memory.get_memory_store", return_value=mock_memory_store):
        result = load_memory({
            "session_id": "test",
            "user_input": "Hello there",
            "detected_language": "english",
        })

    system_content = result["messages"][0].content
    assert "English" in system_content


def test_chinese_input_injects_chinese_instruction(mock_memory_store):
    with patch("core.graph.nodes.load_memory.get_memory_store", return_value=mock_memory_store):
        result = load_memory({
            "session_id": "test",
            "user_input": "你好，帮我查一下",
            "detected_language": "simplified_chinese",
        })

    system_content = result["messages"][0].content
    assert "Chinese" in system_content


def test_traditional_chinese_injects_chinese_instruction(mock_memory_store):
    with patch("core.graph.nodes.load_memory.get_memory_store", return_value=mock_memory_store):
        result = load_memory({
            "session_id": "test",
            "user_input": "請幫我查一下",
            "detected_language": "traditional_chinese",
        })

    system_content = result["messages"][0].content
    assert "Chinese" in system_content
