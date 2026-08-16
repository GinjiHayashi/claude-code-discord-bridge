"""Discord Bot本体。PermissionRequestをDiscordチャンネルに通知し、
ボタン応答をHookHandlerからのHTTPリクエストに対する結果として返す常駐プロセス。
手動起動する(ADR 0003)。
"""

from __future__ import annotations

import asyncio
import os
from pathlib import Path

import discord
from aiohttp import web
from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(REPO_ROOT / ".env")

DISCORD_BOT_TOKEN = os.environ["DISCORD_BOT_TOKEN"]
DISCORD_NOTIFY_CHANNEL_ID = int(os.environ["DISCORD_NOTIFY_CHANNEL_ID"])
DISCORD_ALLOWED_USER_ID = int(os.environ["DISCORD_ALLOWED_USER_ID"])
BRIDGE_LOCAL_AUTH_TOKEN = os.environ["BRIDGE_LOCAL_AUTH_TOKEN"]
BRIDGE_LOCAL_HOST = os.environ.get("BRIDGE_LOCAL_HOST", "127.0.0.1")
BRIDGE_LOCAL_PORT = int(os.environ.get("BRIDGE_LOCAL_PORT", "8765"))
BRIDGE_RESPONSE_TIMEOUT_SECONDS = int(
    os.environ.get("BRIDGE_RESPONSE_TIMEOUT_SECONDS", "21600")
)

DETAIL_MAX_LENGTH = 1500

intents = discord.Intents.default()
client = discord.Client(intents=intents)


class ApprovalView(discord.ui.View):
    def __init__(self, future: asyncio.Future[str], timeout: float) -> None:
        super().__init__(timeout=timeout)
        self._future = future

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != DISCORD_ALLOWED_USER_ID:
            await interaction.response.send_message(
                "この操作を行う権限がありません。", ephemeral=True
            )
            return False
        return True

    async def _finish(self, interaction: discord.Interaction, decision: str) -> None:
        for item in self.children:
            item.disabled = True  # type: ignore[attr-defined]
        label = "✅ 許可されました" if decision == "allow" else "❌ 拒否されました"
        content = interaction.message.content if interaction.message else ""
        await interaction.response.edit_message(content=f"{content}\n\n**{label}**", view=self)
        if not self._future.done():
            self._future.set_result(decision)
        self.stop()

    @discord.ui.button(label="許可", style=discord.ButtonStyle.success, custom_id="approve")
    async def approve(self, interaction: discord.Interaction, _button: discord.ui.Button) -> None:
        await self._finish(interaction, "allow")

    @discord.ui.button(label="拒否", style=discord.ButtonStyle.danger, custom_id="deny")
    async def deny(self, interaction: discord.Interaction, _button: discord.ui.Button) -> None:
        await self._finish(interaction, "deny")

    async def on_timeout(self) -> None:
        for item in self.children:
            item.disabled = True  # type: ignore[attr-defined]
        if not self._future.done():
            self._future.set_result("deny")


def build_message(payload: dict) -> str:
    tool_name = payload.get("tool_name", "unknown")
    tool_input = payload.get("tool_input", {}) or {}
    cwd = payload.get("cwd", "")
    detail = tool_input.get("command") or tool_input.get("file_path") or str(tool_input)
    if len(detail) > DETAIL_MAX_LENGTH:
        detail = detail[:DETAIL_MAX_LENGTH] + "…(省略)"
    return (
        "**PermissionRequest**\n"
        f"ツール: `{tool_name}`\n"
        f"内容: `{detail}`\n"
        f"ディレクトリ: `{cwd}`"
    )


async def request_permission(payload: dict) -> str:
    channel = client.get_channel(DISCORD_NOTIFY_CHANNEL_ID)
    if channel is None:
        channel = await client.fetch_channel(DISCORD_NOTIFY_CHANNEL_ID)

    loop = asyncio.get_running_loop()
    future: asyncio.Future[str] = loop.create_future()
    view = ApprovalView(future, timeout=BRIDGE_RESPONSE_TIMEOUT_SECONDS)
    await channel.send(build_message(payload), view=view)  # type: ignore[union-attr]

    return await future


async def handle_permission_request(request: web.Request) -> web.Response:
    if request.headers.get("Authorization") != f"Bearer {BRIDGE_LOCAL_AUTH_TOKEN}":
        return web.json_response({"error": "unauthorized"}, status=401)
    payload = await request.json()
    decision = await request_permission(payload)
    return web.json_response({"decision": decision})


async def start_http_server() -> None:
    app = web.Application()
    app.router.add_post("/permission-request", handle_permission_request)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, BRIDGE_LOCAL_HOST, BRIDGE_LOCAL_PORT)
    await site.start()
    print(f"Local IPC server listening on http://{BRIDGE_LOCAL_HOST}:{BRIDGE_LOCAL_PORT}")


@client.event
async def on_ready() -> None:
    print(f"Discord Botとしてログインしました: {client.user}")


async def main() -> None:
    await start_http_server()
    await client.start(DISCORD_BOT_TOKEN)


if __name__ == "__main__":
    asyncio.run(main())
