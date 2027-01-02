"""Drive real SDK methods and webhook retry clients up to the aiohttp boundary."""
import asyncio
import json
import os
from unittest.mock import patch

import pytest

from dc_lang import Adapter, JsonTransport, RenderError

SDK = os.getenv("DCL_SDK")
pytestmark = pytest.mark.skipif(SDK not in ("py-cord", "discord.py", "disnake"),
                                reason="requires a supported SDK")


class Session:
    status = 200
    headers = {"Content-Type": "application/json", "content-type": "application/json"}

    def __init__(self):
        self.calls = []
        self.fail = False

    def request(self, method, url, *, data, headers, **options):
        if self.fail:
            raise RuntimeError("offline")
        assert method == "POST"
        if SDK == "py-cord" and hasattr(data, "_fields"):
            data = data._fields[0][2]  # ordinary py-cord multipart response
        elif hasattr(data, "content_type"):
            assert data.content_type == "application/json"
            data = data._value
        else:
            assert headers["Content-Type"] == "application/json"
        self.calls.append((url, data, options))
        return self

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        pass

    async def text(self, **kwargs):
        return '{"interaction":{"id":"123","type":2},"id":"777","channel_id":"321"}'

    def body(self):
        return json.loads(self.calls[-1][1])


def interaction(sdk, bot, session):
    obj = sdk.Interaction.__new__(sdk.Interaction)
    obj._state = bot._connection
    obj._session = session
    obj.id = 123
    obj.application_id = 456
    obj.type = sdk.InteractionType.application_command
    obj.token = "offline"
    return obj


def test_templates(tmp_path):
    asyncio.run(check(tmp_path))


async def check(root):
    sdk = JsonTransport(SDK).sdk
    bot_cls = sdk.Bot if SDK == "py-cord" else sdk.Client
    bot = bot_cls(intents=sdk.Intents.none(), allowed_mentions=sdk.AllowedMentions.none())
    other = bot_cls(intents=sdk.Intents.none())
    session = Session()
    state = bot._connection
    state.http._HTTPClient__session = session
    state.http._global_over = asyncio.Event()
    state.http._global_over.set()
    path = root / "Ping.dc"
    path.write_text('message Ping(name: String) { container { text("pong $name") } }')
    (root / "Form.dc").write_text(
        'modal F(title="Hi", custom_id="f") { label("Hi") { paragraph("x") } }')
    original = sdk.InteractionResponse.send_message
    adapter = Adapter(SDK, bot, root=root)
    try:
        with pytest.raises(ValueError):
            Adapter(SDK, bot)
        obj = interaction(sdk, bot, session)
        if SDK == "py-cord":
            send = sdk.ApplicationContext(bot, obj).respond
        elif SDK == "disnake":
            send = obj.send
        else:
            send = obj.response.send_message
        await send(template="Ping/Ping", name="李", ephemeral=True)
        assert obj.response.is_done()
        url, raw, opts = session.calls[-1]
        assert url.endswith("/interactions/123/offline/callback")
        assert isinstance(raw, bytes)
        assert bool(opts["params"]) == (SDK != "disnake")
        body = session.body()
        assert body["type"] == 4 and body["data"]["flags"] == 32832
        assert body["data"]["allowed_mentions"] == state.allowed_mentions.to_dict()
        assert body["data"]["components"][0]["components"][0]["content"] == "pong 李"
        with pytest.raises(sdk.InteractionResponded):
            await obj.response.send_message(template="Ping/Ping", name="again")
        path.write_text('message Ping(name: String) { text("changed $name") }')
        with patch.object(sdk.Webhook, "_create_message", return_value="result"):
            result = await obj.followup.send(template="Ping/Ping", data={"name": "Ada"})
            assert result == "result"
            assert session.calls[-1][0].endswith("/webhooks/456/offline")
            assert session.body()["components"][0]["content"] == "changed Ada"
            assert session.body()["flags"] == 32768
            if SDK != "discord.py":
                await send(template="Ping/Ping", name="auto", ephemeral=True)
                assert session.body()["flags"] == 32832
        obj = interaction(sdk, bot, session)
        with pytest.raises(RenderError):
            await obj.response.send_modal(template="Ping/Ping", name="x")
        with pytest.raises(RenderError):
            await obj.response.send_message(template="Form/F")
        session.fail = True
        with pytest.raises(RuntimeError, match="offline"):
            await obj.response.send_message(template="Ping/Ping", name="x")
        assert not obj.response.is_done()
        session.fail = False
        await obj.response.send_modal(template="Form/F")
        assert obj.response.is_done()
        assert session.body()["type"] == 9
        assert session.body()["data"]["custom_id"] == "f"
        obj = interaction(sdk, bot, session)
        with pytest.raises(ValueError):
            await obj.response.send_message(template="../Ping/Ping")
        with pytest.raises(TypeError):
            await obj.response.send_message(template="Ping/Ping", data={}, name="a")
        await obj.response.send_message("ordinary")
        assert session.body()["data"]["content"] == "ordinary"
        with pytest.raises(TypeError):
            await interaction(sdk, other, session).response.send_message(template="Ping/Ping")
        nested = root / "second"
        nested.mkdir()
        (nested / "Ping.dc").write_text('message Ping { text("second bot") }')
        second = Adapter(SDK, other, root=nested)
        try:
            fresh = interaction(sdk, other, session)
            await fresh.response.send_message(template="Ping/Ping")
            assert session.body()["data"]["components"][0]["content"] == "second bot"
        finally:
            second.uninstall()
        if SDK == "discord.py":
            from discord.ext.commands import Context
            ctx = Context.__new__(Context)
            ctx._state = state
            ctx.interaction = interaction(sdk, bot, session)
            with patch.object(sdk.Interaction, "is_expired", return_value=False), patch.object(
                    sdk.Interaction, "original_response", return_value="original"):
                assert await ctx.send(template="Ping/Ping", name="ctx") == "original"
        channel = sdk.TextChannel.__new__(sdk.TextChannel)
        channel._state = state
        channel.id = 321
        with patch.object(type(state), "create_message", return_value="message"):
            assert await channel.send(template="Ping/Ping", name="channel") == "message"
            assert session.body()["components"][0]["content"] == "changed channel"
            msg = sdk.Message.__new__(sdk.Message)
            msg._state = state
            msg.channel = channel
            with patch.object(sdk.Message, "to_message_reference_dict", return_value={"message_id": 77}):
                await msg.reply(template="Ping/Ping", name="reply")
                assert session.body()["message_reference"]["message_id"] == 77
    finally:
        adapter.uninstall()
    assert sdk.InteractionResponse.send_message is original
