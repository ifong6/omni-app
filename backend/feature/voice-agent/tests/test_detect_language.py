"""Tests for language detection node."""

from __future__ import annotations

from unittest.mock import patch

import pytest

from core.graph.nodes.detect_language import detect_language


@pytest.mark.asyncio
async def test_detects_english():
    """Pure-ASCII input should be classified as english without calling the language service."""
    result = await detect_language({"user_input": "Hello, how are you?"})
    assert result["detected_language"] == "english"


@pytest.mark.asyncio
async def test_detects_simplified_chinese():
    with patch(
        "core.graph.nodes.detect_language._load_get_response_language",
        return_value=lambda text: "simplified_chinese",
    ):
        result = await detect_language({"user_input": "你好，请帮我创建一个报价单"})
    assert result["detected_language"] == "simplified_chinese"


@pytest.mark.asyncio
async def test_detects_traditional_chinese():
    with patch(
        "core.graph.nodes.detect_language._load_get_response_language",
        return_value=lambda text: "traditional_chinese",
    ):
        result = await detect_language({"user_input": "請幫我製作一個報價單"})
    assert result["detected_language"] == "traditional_chinese"


@pytest.mark.asyncio
async def test_defaults_to_english_on_empty():
    result = await detect_language({"user_input": ""})
    assert result["detected_language"] == "english"


@pytest.mark.asyncio
async def test_defaults_to_english_on_whitespace():
    result = await detect_language({"user_input": "   "})
    assert result["detected_language"] == "english"
