from datetime import UTC, datetime

from aiohttp import web


def create_web_app(bot) -> web.Application:
    app = web.Application()

    async def index(_: web.Request) -> web.Response:
        connected = bot.is_ready()
        status = "Online" if connected else "Starting"
        color = "#22c55e" if connected else "#f59e0b"
        html = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Kingshot Alliance Bot</title>
  <style>
    body {{
      margin: 0;
      min-height: 100vh;
      display: grid;
      place-items: center;
      background: #0f172a;
      color: #e2e8f0;
      font-family: system-ui, sans-serif;
    }}
    main {{
      width: min(90%, 40rem);
      padding: 2rem;
      border: 1px solid #334155;
      border-radius: 1rem;
      background: #1e293b;
      text-align: center;
    }}
    .status {{
      color: {color};
      font-weight: 700;
    }}
  </style>
</head>
<body>
  <main>
    <h1>Kingshot Alliance Bot</h1>
    <p class="status">Discord bot status: {status}</p>
    <p>The bot provides alliance, roster, growth, rankings, event, and outpost tools.</p>
    <p><a href="/health">Health endpoint</a></p>
  </main>
</body>
</html>"""
        return web.Response(text=html, content_type="text/html")

    async def health(_: web.Request) -> web.Response:
        return web.json_response(
            {
                "ok": True,
                "discord_ready": bot.is_ready(),
                "checked_at": datetime.now(UTC).isoformat(),
            }
        )

    app.router.add_get("/", index)
    app.router.add_get("/health", health)
    return app
