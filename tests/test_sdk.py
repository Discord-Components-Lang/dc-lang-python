import asyncio
import inspect
import os
from types import SimpleNamespace
from unittest.mock import AsyncMock
import pytest
import dc_lang as dc
from dc_lang.discord import Adapter

SDK = os.getenv("DCL_SDK")
MESSAGE = dc.render('message M() { text("hello") }', "M")
MODAL = dc.render('modal F(title="Hi", custom_id="f") { label("Hi") { paragraph("x") } }', "F")


@pytest.mark.skipif(not SDK, reason="Set DCL_SDK to an installed SDK")
def test_adapter():
    asyncio.run(check())


async def check():
    adapter = Adapter(SDK)
    sdk = adapter.sdk
    hikari = SDK == "hikari"
    target = SimpleNamespace(send=AsyncMock(), reply=AsyncMock(), respond=AsyncMock(),
                             response=AsyncMock(), followup=AsyncMock(), execute=AsyncMock(),
                             create_initial_response=AsyncMock(), create_modal_response=AsyncMock())
    await adapter.send(target, MESSAGE)
    await adapter.reply(target, MESSAGE)
    await adapter.respond(target, MESSAGE, ephemeral=True)
    await adapter.followup(target, MESSAGE, ephemeral=True)
    await adapter.modal(target, MODAL)
    if hikari:
        methods = [(target.send, sdk.TextableChannel.send), (target.respond, sdk.Message.respond),
                   (target.create_initial_response, sdk.CommandInteraction.create_initial_response),
                   (target.execute, sdk.CommandInteraction.execute),
                   (target.create_modal_response, sdk.CommandInteraction.create_modal_response)]
    else:
        methods = [(target.send, sdk.abc.Messageable.send), (target.reply, sdk.Message.reply),
                   (target.response.send_message, sdk.InteractionResponse.send_message),
                   (target.followup.send, sdk.Webhook.send),
                   (target.response.send_modal, sdk.InteractionResponse.send_modal)]
    for i, (mock, method) in enumerate(methods):
        mock.assert_awaited_once()
        args, kw = mock.await_args
        inspect.signature(method).bind(None, *args, **kw)
        if i == 4 and args:
            assert args[0].to_dict() == MODAL
            continue
        if hikari:
            items = [c.build()[0] for c in kw["components"]]
            if i < 4:
                assert kw["flags"] == (32768 if i < 2 else 32832)
        elif SDK == "disnake":
            from disnake.ui.action_row import normalize_components_to_dict
            items, v2 = normalize_components_to_dict(kw["components"])
            assert v2
        elif "view" in kw:
            view = kw["view"]
            items = view.to_components()
            assert view
            if SDK == "nextcord":
                assert kw["flags"].value == 32768
            else:
                assert view.has_components_v2() if SDK == "discord.py" else view.is_components_v2()
        else:
            items = [c.to_dict() for c in kw["components"]]
        assert items == (MODAL if i == 4 else MESSAGE)["components"]
        if not hikari and i in (2, 3):
            assert kw["ephemeral"]
    with pytest.raises(ValueError):
        await adapter.send(target, MODAL)
    with pytest.raises(ValueError):
        await adapter.modal(target, MESSAGE)

    # Exercise SDK webhook serialization, with the network boundary excluded.
    if not hikari:
        from importlib import import_module
        webhook = import_module(sdk.__name__ + ".webhook.async_")
        options = dict(target.followup.send.await_args.kwargs)
        if SDK == "discord.py":
            options["flags"] = sdk.MessageFlags(ephemeral=options.pop("ephemeral"))
        serialized = webhook.handle_message_parameters(previous_allowed_mentions=None, **options).payload
        assert serialized["flags"] == 32832
        assert serialized["components"] == MESSAGE["components"]


@pytest.mark.skipif(SDK not in ("discord.py", "py-cord", "disnake"), reason="Channel JSON SDK")
def test_json_transport():
    asyncio.run(check_json_transport())


async def check_json_transport():
    import json
    from aiohttp import ClientRequest
    from yarl import URL
    from dc_lang.discord import JsonTransport

    transport = JsonTransport(SDK)
    sdk = Adapter(SDK).sdk
    request = AsyncMock(return_value={"id": "42"})
    state = SimpleNamespace(allowed_mentions=sdk.AllowedMentions.none(),
                            http=SimpleNamespace(request=request),
                            create_message=lambda channel, data: (channel, data))
    channel = SimpleNamespace(id=123, _state=state)
    reference = {"message_id": 456, "channel_id": 123}
    message = SimpleNamespace(channel=channel, to_message_reference_dict=lambda: reference)
    p = dc.compile('message M(name: String) { text("$name") }')
    payload = p.render("M", "💎")
    for reply in (False, True):
        await transport.send_dict(channel, payload, reference=message if reply else None)
        expected = request.await_args.kwargs["json"]
        if reply:
            result = await transport.reply(message, p, "M", "💎")
            assert expected["message_reference"] == reference
        else:
            result = await transport.send(channel, p, "M", name="💎")
            assert "message_reference" not in expected
        assert result == (channel, {"id": "42"})
        route, = request.await_args.args
        assert route.method == "POST" and route.url.endswith("/channels/123/messages")
        req = ClientRequest("POST", URL(route.url), **request.await_args.kwargs)
        assert req.headers["Content-Type"] == "application/json"
        actual = json.loads(req.body._value)
        if SDK == "discord.py":
            assert actual.pop("nonce").isdigit() and expected.pop("nonce").isdigit()
            assert actual["enforce_nonce"]
        assert actual == expected
        assert actual["allowed_mentions"] == state.allowed_mentions.to_dict()
        assert actual["components"] == payload["components"]
    assert "allowed_mentions" not in payload
    modal = dc.compile('modal F(title="Hi", custom_id="f") { label("Hi") { paragraph("x") } }')
    with pytest.raises(dc.RenderError):
        await transport.send(channel, modal, "F")
    with pytest.raises(ValueError):
        await transport.send_dict(channel, MODAL)
    assert request.await_count == 4
    request.side_effect = RuntimeError("SDK error")
    with pytest.raises(RuntimeError, match="SDK error"):
        await transport.send(channel, p, "M", "test")
