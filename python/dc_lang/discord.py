"""Optional transports for rendered DC Lang payloads. No bot credentials needed."""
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
    def __init__(self, library: str):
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
