import asyncio

from app.core.config import get_settings


class TTSUnavailable(RuntimeError):
    pass


class CartesiaTTS:
    def __init__(self) -> None:
        self.settings = get_settings()

    @property
    def configured(self) -> bool:
        return bool(
            self.settings.cartesia_api_key
            and self.settings.cartesia_model_id
            and self.settings.cartesia_voice_id
        )

    async def speak(
        self,
        text: str,
        voice_id: str | None = None,
        language: str | None = None,
    ) -> bytes:
        if not self.settings.cartesia_api_key or not self.settings.cartesia_model_id:
            raise TTSUnavailable("TTS provider is not configured")
        if len(text) > self.settings.tts_max_chars:
            raise TTSUnavailable("Text exceeds the TTS limit")
        selected_voice = voice_id or self.settings.cartesia_voice_id
        if not selected_voice:
            raise TTSUnavailable("No Cartesia voice ID is selected or configured")

        client = None
        try:
            from cartesia import AsyncCartesia

            client = AsyncCartesia(api_key=self.settings.cartesia_api_key)

            async def generate_audio() -> bytes:
                response = await client.tts.generate(
                    model_id=self.settings.cartesia_model_id,
                    transcript=text,
                    voice=selected_voice,
                    output_format={
                        "container": "mp3",
                        "sample_rate": 44100,
                        "bit_rate": 128000,
                    },
                    language=language,
                    extra_headers={"Cartesia-Version": self.settings.cartesia_version},
                )
                chunks: list[bytes] = []
                async for chunk in response.iter_bytes():
                    chunks.append(chunk)
                return b"".join(chunks)

            return await asyncio.wait_for(
                generate_audio(),
                timeout=self.settings.tts_timeout_seconds,
            )
        except asyncio.TimeoutError as exc:
            raise TTSUnavailable("TTS request timed out") from exc
        except TTSUnavailable:
            raise
        except Exception as exc:
            raise TTSUnavailable("TTS provider request failed") from exc
        finally:
            if client is not None and hasattr(client, "close"):
                try:
                    result = client.close()
                    if hasattr(result, "__await__"):
                        await result
                except Exception:
                    pass
