import os
import json
from typing import Dict, Any
from llama_parse import LlamaParse
from ...config.settings import settings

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
        
        # aload_data returns a list of Document objects
        documents = await parser.aload_data(file_path)
        
        # Aggregate content from all pages
        full_content = "\n\n".join([doc.text for doc in documents])
        
        # Return as a structured dict for the pipeline
        return {
            "raw_text": full_content,
            "pages": len(documents),
            "metadata": documents[0].metadata if documents else {}
        }
