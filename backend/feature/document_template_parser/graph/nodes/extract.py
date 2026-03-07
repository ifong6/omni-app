import asyncio
import json
from pathlib import Path
from typing import Dict, Any
from ...services.llamaparse.client import LlamaParseClient
from ...services.kimi.client import KimiClient
from ...prompts.kimi_layout import build_kimi_layout_prompt
from ..DocumentState import DocumentState
from ...config.settings import settings


async def parallel_extract(state: DocumentState) -> DocumentState:
    """
    Layer 1: Parallel extraction using LlamaParse (Data) and Kimi (Layout).
    """
    pdf_ref = state["pdf_ref"]
    screenshot_ref = state["screenshot_ref"]
    job_id = state["job_id"]

    # Initialize clients
    llama_client = LlamaParseClient()
    kimi_client = KimiClient()

    # Build prompt for Kimi
    layout_prompt = build_kimi_layout_prompt()

    # Run in parallel
    parsed_data, layout_response = await asyncio.gather(
        llama_client.parse_pdf(pdf_ref),
        kimi_client.generate_layout(screenshot_ref, layout_prompt),
    )

    # layout_response is now a KimiLayoutOutput object
    layout_scaffold = layout_response.jsx

    # ── Persist Kimi raw output to disk for inspection ──
    job_dir = settings.STORAGE_ROOT / job_id
    job_dir.mkdir(parents=True, exist_ok=True)
    (job_dir / "kimi_layout.jsx").write_text(layout_scaffold, encoding="utf-8")
    (job_dir / "kimi_layout_metadata.json").write_text(
        json.dumps(layout_response.metadata, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(
        f"[EXTRACT] Kimi layout saved to {job_dir / 'kimi_layout.jsx'} ({len(layout_scaffold)} chars)"
    )

    return {
        "parsed_data": parsed_data,
        "layout_scaffold": layout_scaffold,
        "layout_metadata": layout_response.metadata,
        "metadata": {
            **state.get("metadata", {}),
            "kimi_response": layout_response.model_dump(),
        },
    }
