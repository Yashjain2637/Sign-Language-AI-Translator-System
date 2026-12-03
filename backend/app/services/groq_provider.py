import asyncio
import json

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.core.config import get_settings


class RefinementUnavailable(RuntimeError):
    pass


class GroqUnavailable(RefinementUnavailable):
    pass


class RefinementResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    proposed_text: str = Field(min_length=1, max_length=5000)
    uncertainty: float = Field(ge=0, le=1)
    explanation: str = Field(min_length=1, max_length=1000)


REFINEMENT_SCHEMA = {
    "type": "object",
    "properties": {
        "proposed_text": {"type": "string"},
        "uncertainty": {"type": "number"},
        "explanation": {"type": "string"},
    },
    "required": ["proposed_text", "uncertainty", "explanation"],
    "additionalProperties": False,
}


class GroqProvider:
    def __init__(self) -> None:
        self.settings = get_settings()

    @property
    def configured(self) -> bool:
        return bool(self.settings.groq_api_key and self.settings.groq_model)

    async def refine(
        self,
        labels: list[str],
        language: str,
        uncertainties: list[float | None],
        corrections: list[str],
    ) -> RefinementResult:
        if not self.configured:
            raise GroqUnavailable("Groq provider is not configured")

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

        client = None
        try:
            from groq import AsyncGroq

            client = AsyncGroq(
                api_key=self.settings.groq_api_key,
                timeout=self.settings.groq_timeout_seconds,
            )
            response = await asyncio.wait_for(
                client.chat.completions.create(
                    model=self.settings.groq_model,
                    messages=messages,
                    response_format={
                        "type": "json_schema",
                        "json_schema": {
                            "name": "signai_refinement",
                            "strict": True,
                            "schema": REFINEMENT_SCHEMA,
                        },
                    },
                    temperature=0,
                ),
                timeout=self.settings.groq_timeout_seconds,
            )
            if not response.choices:
                raise ValueError("empty completion")
            content = response.choices[0].message.content
            return RefinementResult.model_validate_json(content)
        except (asyncio.TimeoutError, ValidationError, ValueError, TypeError) as exc:
            raise GroqUnavailable("LLM response was unavailable or invalid") from exc
        except Exception as exc:
            raise GroqUnavailable("LLM provider request failed") from exc
        finally:
            if client is not None:
                try:
                    await client.close()
                except Exception:
                    pass
