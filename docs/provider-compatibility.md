# Provider compatibility

SignAI sends only user-confirmed label sequences and optional confidence/correction metadata to its configured text-refinement provider. It never sends webcam frames or landmarks to the LLM. Both providers return a strict JSON object validated by Pydantic before it reaches the editable UI.

## Ollama local provider

Ollama's official local REST API uses `POST /api/chat`. For schema-constrained JSON, pass a JSON Schema object in `format` and set `stream` to `false`; the non-streaming response contains `message.content`. SignAI validates that content with Pydantic and uses a short request timeout. Configure `LLM_PROVIDER=ollama`, `OLLAMA_BASE_URL`, and `OLLAMA_MODEL`; the selected model must already be available to the local or operator-hosted Ollama server. No Ollama API key is assumed. The official guide notes that Ollama Cloud currently does not support structured outputs, so this adapter targets a local/server-hosted endpoint only.

Sources: [Ollama Structured Outputs](https://docs.ollama.com/capabilities/structured-outputs), [Ollama Chat API](https://docs.ollama.com/api/chat), [Ollama API reference](https://github.com/ollama/ollama/blob/main/docs/api.md).

## Groq and Cartesia

Groq structured-output requests use the verified strict JSON Schema chat-completion form. Cartesia is isolated behind `CartesiaTTS`; the API key, model ID and voice ID are backend environment values. Provider activation requires real credentials and a real successful test call; availability flags do not claim a provider request has been made.

The verified Cartesia bytes request accepts an optional `language` or `locale` value (for example `en` or `en-GB`), but never both. SignAI sends only the optional `language` field; it does not request an accent. A requested language does not guarantee a native accent: accent support depends on the selected voice, and Cartesia may fall back to that voice's original accent. Leave the field blank to use the configured model/voice default. Source: [Cartesia TTS Bytes API](https://docs.cartesia.ai/api-reference/tts/bytes), [Cartesia Multilingual Voices](https://docs.cartesia.ai/build-with-cartesia/capability-guides/multilingual-voices).
