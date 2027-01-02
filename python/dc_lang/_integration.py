"""Opt-in template keyword for SDK methods. Resolve each call by connection state."""
import asyncio
from functools import lru_cache, wraps
from importlib import import_module
from pathlib import Path
from weakref import WeakKeyDictionary, ref

from . import TemplateFile

_bindings = WeakKeyDictionary()
_hooks = {}


def _install(cls, name, operation):
    key = cls, name
    if key in _hooks:
        return
    original = getattr(cls, name)

    @wraps(original)
    async def dispatch(target, *args, **kwargs):
        if "template" not in kwargs:
            return await original(target, *args, **kwargs)
        owner = target._parent if operation in ("respond", "modal") else target
        state = getattr(owner, "_state", None)
        binding = _bindings.get(state) if state is not None else None
        if binding is None:
            return await original(target, *args, **kwargs)
        if args:
            raise TypeError("Use keyword arguments or data= with template=")
        return await binding.call(operation, owner, **kwargs)

    _hooks[key] = (original, dispatch, name in vars(cls))
    setattr(cls, name, dispatch)


def _template(root, path):
    return TemplateFile(root / path, root=root)


class Binding:
    def __init__(self, bot, transport, root):
        sdk = transport.sdk
        if not isinstance(bot, sdk.Client):
            raise TypeError("Expected a Client or Bot from the configured SDK")
        state = bot._connection
        if state in _bindings:
            raise ValueError("This bot already has an adapter")
        self.state = ref(state)
        self.transport = transport
        self.root = Path(root).resolve()
        self.files = lru_cache(maxsize=128)(_template)
        _install(sdk.InteractionResponse, "send_message", "respond")
        _install(sdk.InteractionResponse, "send_modal", "modal")
        _install(sdk.Webhook, "send", "followup")
        _install(sdk.abc.Messageable, "send", "send")
        _install(sdk.Message, "reply", "reply")
        if transport.library == "discord.py":
            _install(import_module("discord.ext.commands").Context, "send", "context")
        else:
            method = "respond" if transport.library == "py-cord" else "send"
            _install(sdk.Interaction, method, "auto")
        _bindings[state] = self

    def uninstall(self):
        state = self.state()
        if state is not None:
            _bindings.pop(state, None)
        self.files.cache_clear()
        if not _bindings:
            for (cls, name), (original, dispatch, local) in _hooks.items():
                if getattr(cls, name) is dispatch:
                    if local:
                        setattr(cls, name, original)
                    else:
                        delattr(cls, name)
            _hooks.clear()

    def load(self, spec):
        # Resolve inside the worker, including symlinks. Rust also checks imports.
        parts = spec.split("/")
        if (len(parts) < 2 or any(p in ("", ".", "..") for p in parts)
                or "\\" in spec or ":" in spec):
            raise ValueError("Expected a relative file/template, e.g. Ping/Ping")
        path = Path(*parts[:-1])
        if path.suffix != ".dc":
            path = Path(str(path) + ".dc")
        (self.root / path).resolve().relative_to(self.root)
        return self.files(self.root, path).reload(), parts[-1]

    async def call(self, operation, target, /, *, template, data=None, ephemeral=False, **values):
        if data is not None and values:
            raise TypeError("Use either data= or named template arguments")
        if not isinstance(ephemeral, bool):
            raise TypeError("ephemeral must be a bool")
        context = operation == "context"
        if context:
            if target.interaction is not None and not target.interaction.is_expired():
                target, operation = target.interaction, "auto"
            else:
                operation = "send"
        if ephemeral and operation in ("send", "reply", "modal"):
            raise ValueError("ephemeral requires an interaction message")
        program, name = await asyncio.to_thread(self.load, template)
        args = (program, name, data if data is not None else values)
        tx = self.transport
        if operation == "auto":
            if target.response.is_done():
                result = await tx.followup(target, *args, ephemeral=ephemeral)
            else:
                result = await tx.respond(target, *args, ephemeral=ephemeral)
                if context:
                    if isinstance(result.resource, tx.sdk.InteractionMessage):
                        return result.resource
                    return await target.original_response()
            return None if tx.library == "disnake" else result
        if operation == "respond":
            return await tx.respond(target, *args, ephemeral=ephemeral)
        if operation == "followup":
            return await tx._followup(target, program, name, args[2:], {}, ephemeral)
        if operation == "modal":
            return await tx.modal(target, *args)
        if operation == "reply":
            return await tx.reply(target, *args)
        return await tx.send(await target._get_channel(), *args)
