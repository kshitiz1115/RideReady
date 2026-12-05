import asyncio

import httpx

from app.main import app


async def _request_health() -> httpx.Response:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.get("/api/v1/health")


def test_health_endpoint_reports_api_liveness() -> None:
    response = asyncio.run(_request_health())
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "mobilitymate-api"}
    assert response.headers.get("x-request-id")
