"""Compile DC Lang sources and render plain Python payloads."""
import asyncio
import json
from functools import lru_cache
from pathlib import Path
from threading import Lock

from ._native import Compiled, import_json, import_file

__all__ = ["CompileError", "RenderError", "Program", "TemplateFile", "compile",
           "render", "render_async", "clear_cache", "import_json", "import_file"]


class CompileError(ValueError):
    def __init__(self, diagnostic):
        self.diagnostic = diagnostic
        start = diagnostic["start"]
        super().__init__(f"{diagnostic['code']} {start['line'] + 1}:{start['column'] + 1} "
                         f"{diagnostic['message']}")


class RenderError(ValueError):
    pass


class Program:
    def __init__(self, source: str):
        try:
            self._ast = Compiled(source)
        except ValueError as exc:
            raise CompileError(json.loads(str(exc))) from None

    def render(self, template: str, /, *args, **kwargs) -> dict:
        if args and kwargs:
            raise TypeError("Use either positional or named arguments")
        if len(args) == 1 and isinstance(args[0], (dict, list, tuple)):
            data = args[0]
        else:
            data = args or kwargs
        encoded = json.dumps(data, ensure_ascii=False, allow_nan=False)
        try:
            return json.loads(self._ast.render(template, encoded))
        except ValueError as exc:
            raise RenderError(str(exc)) from None

    async def render_async(self, template, /, *args, **kwargs):
        return await asyncio.to_thread(self.render, template, *args, **kwargs)


compile = lru_cache(maxsize=128)(Program)
clear_cache = compile.cache_clear


def render(source: str, template: str, /, *args, **kwargs) -> dict:
    return compile(source).render(template, *args, **kwargs)


async def render_async(source, template, /, *args, **kwargs):
    return await asyncio.to_thread(render, source, template, *args, **kwargs)


class TemplateFile:
    """Check UTF-8 content on use. A failed reload leaves last_good intact."""

    def __init__(self, path):
        self.path = Path(path)
        self.last_good = None
        self._source = None
        self._lock = Lock()

    def reload(self) -> Program:
        with self._lock:
            source = self.path.read_text(encoding="utf-8")
            if source != self._source:
                self.last_good = compile(source)
                self._source = source
            return self.last_good

    def render(self, template, /, *args, **kwargs):
        return self.reload().render(template, *args, **kwargs)

    async def render_async(self, template, /, *args, **kwargs):
        return await asyncio.to_thread(self.render, template, *args, **kwargs)
