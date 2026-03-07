import httpx
import json
import base64
from typing import Dict, Any, List
from ...config.settings import settings
from ...graph.models import GeminiDiagnosisOutput

class GeminiClient:
    def __init__(self):
        self.api_key = settings.OPENROUTER_API_KEY
        self.model = settings.GEMINI_MODEL
        self.base_url = "https://openrouter.ai/api/v1/chat/completions"

    async def interpret_diff(self, diff_image_path: str, prompt: str) -> GeminiDiagnosisOutput:
        """
        Sends a diff interpretation prompt with a diff image to Gemini via OpenRouter.
        Returns parsed GeminiDiagnosisOutput model.
        """
        image_data = self._encode_image(diff_image_path)
        
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "HTTP-Referer": "https://omni-app.local",
            "X-Title": "Omni App Document Parser",
            "Content-Type": "application/json"
        }
        
        messages = [
            {"role": "system", "content": "You are a helpful AI assistant. Output strictly valid JSON."},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:image/png;base64,{image_data}"
                        }
                    }
                ]
            }
        ]
        
        async with httpx.AsyncClient() as client:
            response = await client.post(
                self.base_url,
                headers=headers,
                json={
                    "model": self.model,
                    "messages": messages,
                    "temperature": 0.2,
                    "response_format": {"type": "json_object"}
                },
                timeout=60.0
            )
            response.raise_for_status()
            result = response.json()
            content = result["choices"][0]["message"]["content"]
            
            # Clean up potential markdown code blocks
            content = self._clean_json_string(content)
            
            try:
                data = json.loads(content)
                return GeminiDiagnosisOutput.model_validate(data)
            except json.JSONDecodeError as e:
                import re
                match = re.search(r'\{.*\}', content, re.DOTALL)
                if match:
                    data = json.loads(match.group(0))
                    return GeminiDiagnosisOutput.model_validate(data)
                raise ValueError(f"Failed to parse JSON from Gemini response: {content[:200]}...") from e

    def _encode_image(self, image_path: str) -> str:
        with open(image_path, "rb") as image_file:
            return base64.b64encode(image_file.read()).decode('utf-8')

    def _clean_json_string(self, s: str) -> str:
        s = s.strip()
        if s.startswith("```json"):
            s = s[7:]
        if s.startswith("```"):
            s = s[3:]
        if s.endswith("```"):
            s = s[:-3]
        return s.strip()
