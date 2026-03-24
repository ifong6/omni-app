import httpx
import json
import base64
from typing import Dict, Any
from ...config.settings import settings
from ...graph.models import KimiLayoutOutput


class KimiClient:
    def __init__(self):
        self.model = settings.KIMI_MODEL

        # Determine base URL and API key
        if settings.KIMI_BASE_URL:
            # Explicit override (now defaults to Moonshot native API)
            self.base_url = settings.KIMI_BASE_URL
            self.api_key = (
                settings.MOONSHOT_API_KEY
                if "moonshot" in self.base_url
                else settings.OPENROUTER_API_KEY
            )
            if "moonshot" in self.base_url:
                print(f"[KIMI CLIENT] Using Moonshot native API")
            else:
                print(f"[KIMI CLIENT] Using OpenRouter API")
        elif self.model.startswith("moonshot-") or self.model.startswith("kimi-"):
            # Native Moonshot model format
            self.base_url = "https://api.moonshot.ai/v1/chat/completions"
            self.api_key = settings.MOONSHOT_API_KEY
            print(f"[KIMI CLIENT] Using Moonshot native API")
        else:
            # OpenRouter proxy
            self.base_url = "https://openrouter.ai/api/v1/chat/completions"
            self.api_key = settings.OPENROUTER_API_KEY
            print(f"[KIMI CLIENT] Using OpenRouter API")

    async def generate_layout(
        self, screenshot_path: str, prompt: str
    ) -> KimiLayoutOutput:
        print(
            f"[KIMI CLIENT] generate_layout called with screenshot_path={screenshot_path} and prompt={prompt}"
        )
        print(f"[KIMI CLIENT] Using model: {self.model}, base_url: {self.base_url}")
        image_data = self._encode_image(screenshot_path)
        print(f"[KIMI CLIENT] Image encoded, size: {len(image_data)} chars")

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

        # Add OpenRouter-specific headers if using OpenRouter
        if "openrouter" in self.base_url:
            headers["HTTP-Referer"] = "https://omni-app.local"
            headers["X-Title"] = "Omni App Document Parser"

        messages = [
            {
                "role": "system",
                "content": "You are a helpful AI assistant. Output strictly valid JSON.",
            },
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:image/png;base64,{image_data}"},
                    },
                ],
            },
        ]

        # Build request payload
        payload = {
            "model": self.model,
            "messages": messages,
        }

        # Kimi K2.5 requires temperature=1 (Moonshot native API constraint)
        if "moonshot" in self.base_url:
            payload["temperature"] = 1
            print(f"[KIMI CLIENT] Using temperature=1 (Moonshot API requirement)")
        else:
            payload["temperature"] = 0.2
            print(f"[KIMI CLIENT] Using temperature=0.2")

        # Only add response_format for OpenRouter (not supported by Moonshot native API)
        if "openrouter" in self.base_url:
            payload["response_format"] = {"type": "json_object"}
            print(f"[KIMI CLIENT] Using JSON response format (OpenRouter)")

        print(
            f"[KIMI CLIENT] Payload summary: model={payload['model']}, temp={payload.get('temperature')}, response_format={payload.get('response_format')}"
        )
        print(
            f"[KIMI CLIENT] Message count: {len(messages)}, Image size in base64: {len(image_data)} chars"
        )
        print(f"[KIMI CLIENT] Sending request to {self.base_url}...")
        async with httpx.AsyncClient(timeout=120.0) as client:
            try:
                import time

                start_time = time.time()
                response = await client.post(
                    self.base_url, headers=headers, json=payload
                )
                elapsed = time.time() - start_time
                print(
                    f"[KIMI CLIENT] Response status: {response.status_code} (took {elapsed:.2f}s)"
                )
                response.raise_for_status()
                result = response.json()
                print(f"[KIMI CLIENT] Response received successfully")
            except httpx.TimeoutException as e:
                print(f"[KIMI CLIENT ERROR] Request timeout after 120s")
                print(
                    f"[KIMI CLIENT ERROR] This suggests the API is not responding. Check:"
                )
                print(f"  1. Network connectivity")
                print(f"  2. API service status (OpenRouter or Moonshot)")
                print(f"  3. API key validity")
                raise
            except httpx.HTTPStatusError as e:
                print(
                    f"[KIMI CLIENT ERROR] HTTP error: {e.response.status_code}, body: {e.response.text[:500]}"
                )
                raise
            except Exception as e:
                print(
                    f"[KIMI CLIENT ERROR] Unexpected error: {type(e).__name__}: {str(e)}"
                )
                raise
            content = result["choices"][0]["message"]["content"]
            if content is None:
                raise ValueError("Kimi returned empty content (None) in response")

            # Clean up potential markdown code blocks
            content = self._clean_json_string(content)

            try:
                data = json.loads(content)
                # If wrapped in "output" or similar, try to extract, but prompt asks for top-level object
                return KimiLayoutOutput.model_validate(data)
            except json.JSONDecodeError as e:
                # Fallback via regex
                import re

                match = re.search(r"\{.*\}", content, re.DOTALL)
                if match:
                    data = json.loads(match.group(0))
                    return KimiLayoutOutput.model_validate(data)
                raise ValueError(
                    f"Failed to parse JSON from Kimi response: {content[:200]}..."
                ) from e

    def _encode_image(self, image_path: str) -> str:
        """Encode image to base64."""
        with open(image_path, "rb") as image_file:
            return base64.b64encode(image_file.read()).decode("utf-8")

    def _clean_json_string(self, s: str) -> str:
        s = s.strip()
        if s.startswith("```json"):
            s = s[7:]
        if s.startswith("```"):
            s = s[3:]
        if s.endswith("```"):
            s = s[:-3]
        return s.strip()
