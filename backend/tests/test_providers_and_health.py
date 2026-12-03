import pytest
from app.services.groq_provider import RefinementResult
from app.services.cartesia_tts import CartesiaTTS, TTSUnavailable

def test_strict_llm_result_rejects_extra_fields():
    valid=RefinementResult.model_validate({'proposed_text':'hello','uncertainty':.2,'explanation':'conservative'})
    assert valid.proposed_text=='hello'
    with pytest.raises(Exception): RefinementResult.model_validate({'proposed_text':'hello','uncertainty':.2,'explanation':'x','tool_call':'rm -rf'})

@pytest.mark.asyncio
async def test_tts_reports_unconfigured_without_request(monkeypatch):
    monkeypatch.setattr('app.services.cartesia_tts.get_settings',lambda: type('S',(),{'cartesia_api_key':None,'cartesia_model_id':None,'cartesia_voice_id':None,'tts_max_chars':1000,'tts_timeout_seconds':1})())
    with pytest.raises(TTSUnavailable,match='not configured'):
        await CartesiaTTS().speak('hello')
