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
