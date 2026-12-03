import pytest
from httpx import ASGITransport, AsyncClient
from app.main import app

@pytest.mark.asyncio
async def test_liveness_is_independent_of_database():
    async with AsyncClient(transport=ASGITransport(app=app),base_url='http://test') as client:
        response=await client.get('/health/live')
    assert response.status_code==200 and response.json()['status']=='ok'

@pytest.mark.asyncio
async def test_unknown_api_does_not_use_spa_fallback():
    async with AsyncClient(transport=ASGITransport(app=app),base_url='http://test') as client:
        response=await client.get('/api/v1/not-a-route')
    assert response.status_code==404
