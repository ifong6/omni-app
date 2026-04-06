import asyncio
import logging
import os
import json
from typing import Dict, Any
from llama_parse import LlamaParse
from ...config.settings import settings

logger = logging.getLogger(__name__)

LLAMAPARSE_TIMEOUT = 180  # 3 minutes


class LlamaParseClient:
    def __init__(self):
        self.api_key = settings.LLAMA_CLOUD_API_KEY
        if not self.api_key:
            raise ValueError("LLAMA_CLOUD_API_KEY is not set")

    async def parse_pdf(self, file_path: str) -> Dict[str, Any]:
        """
        Parses a PDF using LlamaCloud and returns structured content.
        """
        parser = LlamaParse(
            api_key=self.api_key,
            result_type="markdown",  # Valid options: "text", "markdown", "json"
            verbose=True,
            language="en" # default to english, or configurable
        )

        try:
            # aload_data returns a list of Document objects
            documents = await asyncio.wait_for(
                parser.aload_data(file_path),
                timeout=LLAMAPARSE_TIMEOUT,
            )
        except asyncio.TimeoutError:
            raise TimeoutError(
                f"LlamaParse timed out after {LLAMAPARSE_TIMEOUT}s parsing PDF. "
                "The document may be too large or the service may be slow. Please try again."
            )
        except Exception as e:
            logger.exception("LlamaParse failed for %s", file_path)
            raise RuntimeError(
                f"Failed to extract text from PDF: {type(e).__name__}: {e}"
            ) from e

        if not documents:
            raise RuntimeError(
                "LlamaParse returned no content. The PDF may be empty or unreadable."
            )

        # Aggregate content from all pages
        full_content = "\n\n".join([doc.text for doc in documents])

        # Return as a structured dict for the pipeline
        return {
            "raw_text": full_content,
            "pages": len(documents),
            "metadata": documents[0].metadata if documents else {}
        }
