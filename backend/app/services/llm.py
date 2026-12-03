from app.core.config import get_settings
from app.services.groq_provider import GroqProvider
from app.services.ollama_provider import OllamaProvider


def get_refiner():
    if get_settings().llm_provider == "ollama":
        return OllamaProvider()
    return GroqProvider()
