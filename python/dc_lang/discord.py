"""Optional transports for rendered DC Lang payloads. No bot credentials needed."""
import json
import secrets
from importlib import import_module, metadata


class _Component:
    def __init__(self, data):
        self.data = data
        self.type = data["type"]

    def to_dict(self):  # nextcord
        return self.data

    def build(self):  # hikari ComponentBuilder
        return self.data, []


def _installed(name):
    try:
        metadata.version(name)
    except metadata.PackageNotFoundError:
        return False
    return True


class Adapter:
    def __init__(self, library: str, bot=None, *, root="templates"):
        module = library
        if library in ("discord.py", "py-cord"):
            if _installed("discord.py") and _installed("py-cord"):
                raise ImportError("Install discord.py and py-cord in separate environments")
            if not _installed(library):
                raise ImportError(f"Install {library} first")
            module = "discord"
        elif library not in ("disnake", "nextcord", "hikari"):
            raise ValueError(f"Unsupported Discord SDK: {library}")
        self.library = library
        self.sdk = import_module(module)

        self._binding = None
        if bot is not None:
            from ._integration import Binding
            self._binding = Binding(bot, JsonTransport(library), root)

    def uninstall(self):
        """Remove template support for this bot and restore unused SDK methods."""
        if self._binding is not None:
            self._binding.uninstall()
            self._binding = None

    def _components(self, items):
        if self.library == "disnake":
            from disnake.ui.item import UIComponent

            class Component(UIComponent):
                is_v2 = True
                __repr_attributes__ = ()
                _underlying = None

                def __init__(self, data):
                    self.data = data

                def to_component_dict(self):
                    return self.data

            return [Component(item) for item in items]
        return [_Component(item) for item in items]

    def _message(self, payload, ephemeral=None):
        if payload.get("flags") != 32768 or "title" in payload:
            raise ValueError("Expected a rendered Components V2 message")
        items = payload["components"]
        if self.library == "hikari":
            return dict(components=self._components(items), flags=32768 | (64 if ephemeral else 0))
        options = {} if ephemeral is None else dict(ephemeral=ephemeral)
        if self.library == "disnake" or (self.library == "nextcord" and ephemeral is not None):
            return dict(components=self._components(items), **options)

        ui = self.sdk.ui
        if self.library == "nextcord":
            base = ui.View
            flags = self.sdk.MessageFlags()
            flags.is_components_v2 = True
            options["flags"] = flags
        elif self.library == "discord.py":
            base = ui.LayoutView
        else:
            base = ui.DesignerView

        class PayloadView(base):
            def to_components(self):
                return items

            def has_components_v2(self):
                return True

            def is_components_v2(self):
                return True

            def is_dispatchable(self):
                return False

        view = (PayloadView(timeout=None, prevent_update=False)
                if self.library == "nextcord" else PayloadView())
        return dict(view=view, **options)

    async def send(self, channel, payload):
        return await channel.send(**self._message(payload))

    async def reply(self, message, payload):
        if self.library == "hikari":
            return await message.respond(reply=True, **self._message(payload))
        return await message.reply(**self._message(payload))

    async def respond(self, interaction, payload, *, ephemeral=False):
        options = self._message(payload, ephemeral)
        if self.library == "hikari":
            return await interaction.create_initial_response(
                self.sdk.ResponseType.MESSAGE_CREATE, **options)
        return await interaction.response.send_message(**options)

    async def followup(self, interaction, payload, *, ephemeral=False):
        options = self._message(payload, ephemeral)
        if self.library == "hikari":
            return await interaction.execute(**options)
        return await interaction.followup.send(**options)

    async def modal(self, interaction, payload):
        if "title" not in payload or "custom_id" not in payload:
            raise ValueError("Expected a rendered modal")
        header = dict(title=payload["title"], custom_id=payload["custom_id"])
        if self.library in ("disnake", "hikari"):
            send = (interaction.create_modal_response if self.library == "hikari"
                    else interaction.response.send_modal)
            return await send(**header, components=self._components(payload["components"]))

        class PayloadModal(self.sdk.ui.Modal):
            def to_dict(self):
                return payload

        if self.library == "nextcord":
            header["auto_defer"] = False
        return await interaction.response.send_modal(PayloadModal(timeout=300, **header))


class JsonTransport:
    """Render request bodies in Rust and send through the connected SDK."""

    def __init__(self, library: str):
        if library not in ("discord.py", "py-cord", "disnake"):
            raise ValueError(f"Unsupported JSON transport: {library}")
        sdk = Adapter(library).sdk
        self.library = library
        self.sdk = sdk
        self._webhooks = import_module(sdk.__name__ + ".webhook.async_").async_context
        self._route = import_module(sdk.__name__ + ".http").Route
        self._nonce = library == "discord.py"

    def _fields(self, channel, reference):
        fields = {}
        mentions = channel._state.allowed_mentions
        if mentions is not None:
            fields["allowed_mentions"] = mentions.to_dict()
        if self._nonce:
            fields.update(content=None, tts=False, nonce=str(secrets.randbits(64)), enforce_nonce=True)
        if reference is not None:
            fields["message_reference"] = reference.to_message_reference_dict()
        return fields

    async def _post(self, channel, **body):
        state = channel._state
        route = self._route("POST", "/channels/{channel_id}/messages", channel_id=channel.id)
        data = await state.http.request(route, **body)
        return state.create_message(channel=channel, data=data)

    async def send_dict(self, channel, payload, *, reference=None):
        """Pass rendered components to the SDK JSON encoder."""
        if payload.get("flags") != 32768 or "title" in payload:
            raise ValueError("Expected a rendered Components V2 message")
        body = dict(components=payload["components"], flags=32768, **self._fields(channel, reference))
        return await self._post(channel, json=body)

    async def send(self, channel, program, template, /, *args, **kwargs):
        return await self._render_post(channel, None, program, template, args, kwargs)

    async def reply(self, message, program, template, /, *args, **kwargs):
        return await self._render_post(message.channel, message, program, template, args, kwargs)

    async def _render_post(self, channel, reference, program, template, args, kwargs):
        from aiohttp.payload import BytesPayload
        from . import TemplateFile

        if isinstance(program, TemplateFile):
            program = program.reload()
        fields = self._fields(channel, reference)
        raw = program._json(template, args, kwargs, json.dumps(fields) if fields else "{}")
        # SDK request(json=...) would encode the body again. aiohttp supplies the MIME header.
        return await self._post(channel, data=BytesPayload(raw, content_type="application/json"))

    @staticmethod
    def _body(state, program, template, args, kwargs, ephemeral, callback=None):
        from . import TemplateFile

        if isinstance(program, TemplateFile):
            program = program.reload()
        if callback == 9:
            return program._json(template, args, kwargs, None, callback)
        fields = {}
        if ephemeral:
            fields["flags"] = 32768 | 64
        if state.allowed_mentions is not None:
            fields["allowed_mentions"] = state.allowed_mentions.to_dict()
        return program._json(template, args, kwargs, json.dumps(fields), callback)

    def _proxy(self, client):
        if self.library == "disnake":
            return {}
        return dict(proxy=client.proxy, proxy_auth=client.proxy_auth)

    async def respond(self, interaction, program, template, /, *args, ephemeral=False, **kwargs):
        return await self._callback(interaction, program, template, args, kwargs, ephemeral, 4)

    async def modal(self, interaction, program, template, /, *args, **kwargs):
        return await self._callback(interaction, program, template, args, kwargs, False, 9)

    async def _callback(self, parent, program, template, args, kwargs, ephemeral, kind):
        response = parent.response
        if response.is_done():
            raise self.sdk.InteractionResponded(parent)
        if kind == 9 and parent.type == self.sdk.InteractionType.modal_submit:
            if self.library == "disnake":
                raise self.sdk.ModalChainNotSupported(parent)
            raise ValueError("Cannot open a modal from a modal submission")
        raw = self._body(parent._state, program, template, args, kwargs, ephemeral, kind)
        route = self._route("POST", "/interactions/{webhook_id}/{webhook_token}/callback",
                            webhook_id=parent.id, webhook_token=parent.token)
        request = self._webhooks.get().request(
            route, session=_JsonSession(parent._session, raw),
            params=None if self.library == "disnake" else {"with_response": "1"},
            **self._proxy(parent._state.http),
        )
        # Mirror SDK acknowledgement only after the POST succeeds.
        if self.library == "py-cord":
            result = await response._locked_response(request)
            response._responded = True
            await response._process_callback_response(result)
            return parent
        try:
            result = await request
        except self.sdk.NotFound as exc:
            if self.library == "disnake" and exc.code == 10062 and kind == 4:
                raise self.sdk.InteractionTimedOut(parent) from exc
            raise
        response._response_type = self.sdk.InteractionResponseType(kind)
        if self.library == "discord.py":
            return self.sdk.InteractionCallbackResponse(
                data=result, parent=parent, state=parent._state, type=response._response_type
            )

    async def followup(self, interaction, program, template, /, *args, ephemeral=False, **kwargs):
        return await self._followup(interaction.followup, program, template, args, kwargs, ephemeral)

    async def _followup(self, hook, program, template, args, kwargs, ephemeral):
        if hook.type != self.sdk.WebhookType.application or not hook.token:
            raise ValueError("Expected an interaction followup webhook")
        raw = self._body(hook._state, program, template, args, kwargs, ephemeral)
        result = await self._webhooks.get().execute_webhook(
            hook.id, hook.token, session=_JsonSession(hook.session, raw),
            wait=True, with_components=True, **self._proxy(hook),
        )
        if self.library == "discord.py":
            return hook._create_message(result, thread=self.sdk.utils.MISSING)
        return hook._create_message(result)


class _JsonSession:
    """One SDK webhook request, including retries. Never modify the shared session."""

    def __init__(self, session, raw):
        self.session = session
        self.raw = raw

    def request(self, method, url, *, data, headers, **options):
        if data is not None:
            raise RuntimeError("Unexpected SDK webhook body")
        return self.session.request(method, url, data=self.raw,
                                    headers={**headers, "Content-Type": "application/json"},
                                    **options)
