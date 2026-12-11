from aiohttp.test_utils import TestClient, TestServer

from kingshot_bot.web_server import create_web_app


class FakeBot:
    def is_ready(self) -> bool:
        return True


async def test_home_page_and_health_endpoint():
    client = TestClient(TestServer(create_web_app(FakeBot())))
    await client.start_server()

    home = await client.get("/")
    health = await client.get("/health")

    assert home.status == 200
    assert "Kingshot Alliance Bot" in await home.text()
    assert health.status == 200
    assert (await health.json())["discord_ready"] is True

    await client.close()
