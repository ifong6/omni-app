"""Tests for keyword-based routing into the orchestrator branch."""

from __future__ import annotations

import pytest

from core.graph.nodes.intent_router import intent_router


@pytest.mark.asyncio
async def test_routes_template_creation_to_redirect():
    """Template-create intent should redirect, not go to orchestrator."""
    result = await intent_router({"user_input": "Create a template based on this invoice"})

    assert result == {"template_redirect": True, "orchestrator_route": False,
                      "voice_confirm": False, "voice_cancel": False}


@pytest.mark.asyncio
async def test_routes_finance_requests():
    result = await intent_router({"user_input": "Please reconcile this bank statement"})

    assert result == {"template_redirect": False, "orchestrator_route": True,
                      "voice_confirm": False, "voice_cancel": False}


@pytest.mark.asyncio
async def test_keeps_general_conversation_local():
    result = await intent_router({"user_input": "How are you doing today?"})

    assert result == {"template_redirect": False, "orchestrator_route": False,
                      "voice_confirm": False, "voice_cancel": False}


@pytest.mark.asyncio
async def test_routes_chinese_template_creation():
    """Simplified Chinese template-create intent should redirect."""
    result = await intent_router({"user_input": "帮我创建一个模板"})
    assert result == {"template_redirect": True, "orchestrator_route": False,
                      "voice_confirm": False, "voice_cancel": False}


@pytest.mark.asyncio
async def test_routes_traditional_chinese_template_creation():
    """Traditional Chinese template-create intent should redirect."""
    result = await intent_router({"user_input": "幫我製作一個模板"})
    assert result == {"template_redirect": True, "orchestrator_route": False,
                      "voice_confirm": False, "voice_cancel": False}


@pytest.mark.asyncio
async def test_routes_chinese_finance_requests():
    """Chinese finance intent should route to orchestrator."""
    result = await intent_router({"user_input": "请帮我处理这张发票"})
    assert result == {"template_redirect": False, "orchestrator_route": True,
                      "voice_confirm": False, "voice_cancel": False}


@pytest.mark.asyncio
async def test_routes_chinese_hr_requests():
    """Chinese HR intent should route to orchestrator."""
    result = await intent_router({"user_input": "帮我查询员工的工资"})
    assert result == {"template_redirect": False, "orchestrator_route": True,
                      "voice_confirm": False, "voice_cancel": False}


@pytest.mark.asyncio
async def test_keeps_chinese_general_conversation_local():
    result = await intent_router({"user_input": "你今天好吗？"})
    assert result == {"template_redirect": False, "orchestrator_route": False,
                      "voice_confirm": False, "voice_cancel": False}


@pytest.mark.asyncio
async def test_routes_yes_as_voice_confirm():
    result = await intent_router({"user_input": "yes"})
    assert result.get("voice_confirm") is True


@pytest.mark.asyncio
async def test_routes_confirm_as_voice_confirm():
    result = await intent_router({"user_input": "confirm"})
    assert result.get("voice_confirm") is True


@pytest.mark.asyncio
async def test_routes_no_as_voice_cancel():
    result = await intent_router({"user_input": "no"})
    assert result.get("voice_cancel") is True


@pytest.mark.asyncio
async def test_routes_chinese_confirm():
    result = await intent_router({"user_input": "确认"})
    assert result.get("voice_confirm") is True


@pytest.mark.asyncio
async def test_routes_chinese_cancel():
    result = await intent_router({"user_input": "取消"})
    assert result.get("voice_cancel") is True
