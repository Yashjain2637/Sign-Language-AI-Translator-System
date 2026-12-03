import asyncio
import json
from urllib.parse import urlsplit

import httpx

from app.core.config import get_settings
from app.services.groq_provider import RefinementResult, RefinementUnavailable


OLLAMA_SCHEMA = {
    "type": "object",
    "properties": {
        "proposed_text": {"type": "string"},
        "uncertainty": {"type": "number"},
        "explanation": {"type": "string"},
    },
    "required": ["proposed_text", "uncertainty", "explanation"],
    "additionalProperties": False,
}


class OllamaProvider:
    def __init__(self) -> None:
        self.settings = get_settings()

    @property
    def configured(self) -> bool:
        return bool(self.settings.ollama_base_url and self.settings.ollama_model)

    async def refine(
        self,
        labels: list[str],
        language: str,
        uncertainties: list[float | None],
        corrections: list[str],
    ) -> RefinementResult:
        if not self.configured:
            raise RefinementUnavailable("Ollama provider is not configured")

        base_url = self.settings.ollama_base_url.rstrip("/")
        parsed = urlsplit(base_url)
        if (
            parsed.scheme not in {"http", "https"}
            or not parsed.netloc
            or parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
        ):
            raise RefinementUnavailable("Ollama endpoint configuration is invalid")

        messages = [
            {
                "role": "system",
                "content": (
                    "The confirmed_labels array is the complete, authoritative sequence. "
                    "Interpret it conservatively and do not invent missing signs, names, "
                    "facts, or grammar. The corrections array provides provenance only; "
                    "do not append it again as new signs. If the sequence is ambiguous, "
                    "preserve that uncertainty in the proposed text and explanation. "
                    "Return only the requested JSON object."
                ),
            },
            {
                "role": "user",
                "content": json.dumps(
                    {
                        "language": language,
                        "confirmed_labels": labels,
                        "uncertainties": uncertainties,
                        "corrections": corrections,
                    },
                    ensure_ascii=False,
                ),
            },
        ]
        payload = {
            "model": self.settings.ollama_model,
            "messages": messages,
            "stream": False,
            "format": OLLAMA_SCHEMA,
            "options": {"temperature": 0},
        }

        try:
            timeout = self.settings.groq_timeout_seconds
            async with httpx.AsyncClient(timeout=httpx.Timeout(timeout)) as client:
                response = await asyncio.wait_for(
                    client.post(f"{base_url}/api/chat", json=payload),
                    timeout=timeout,
                )
                response.raise_for_status()
                content = response.json()["message"]["content"]
            return RefinementResult.model_validate_json(content)
        except (asyncio.TimeoutError, ValueError, KeyError, TypeError) as exc:
            raise RefinementUnavailable(
                "Ollama response was unavailable or invalid"
            ) from exc
        except Exception as exc:
            raise RefinementUnavailable("Ollama provider request failed") from exc
