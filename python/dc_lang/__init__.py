"""Compile DC Lang sources and render plain Python payloads."""
import asyncio
import json
from functools import lru_cache
from pathlib import Path
from threading import Lock

from ._native import Compiled, import_json, import_file

__all__ = ["CompileError", "RenderError", "Program", "TemplateFile", "compile", "compile_project",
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

    @staticmethod
    def _encode(args, kwargs):
        if args and kwargs:
            raise TypeError("Use either positional or named arguments")
        if len(args) == 1 and isinstance(args[0], (dict, list, tuple)):
            data = args[0]
        else:
            data = args or kwargs
        return json.dumps(data, ensure_ascii=False, allow_nan=False)

    def render_json(self, template: str, /, *args, **kwargs) -> bytes:
        """Return UTF-8 JSON from Rust without building a Python component tree."""
        return self._json(template, args, kwargs, None)

    def _json(self, template, args, kwargs, fields, callback=None):
        encoded = self._encode(args, kwargs)
        try:
            return self._ast.render_json(template, encoded, fields, callback)
        except ValueError as exc:
            raise RenderError(str(exc)) from None

    def render(self, template: str, /, *args, **kwargs) -> dict:
        encoded = self._encode(args, kwargs)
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


def compile_project(entry: str, files: dict[str, str]) -> Program:
    """Compile a closed virtual project with slash-separated relative paths."""
    result = Program.__new__(Program)
    try:
        result._ast = Compiled.project(entry, files)
    except ValueError as exc:
        raise CompileError(json.loads(str(exc))) from None
    return result


class TemplateFile:
    """Check UTF-8 content on use. A failed reload leaves last_good intact."""

    def __init__(self, path, *, root=None):
        self.path = Path(path)
        self.last_good = None
        self.root = Path(root) if root is not None else self.path.parent
        self._entry = self.path.absolute().relative_to(self.root.absolute()).as_posix()
        self._lock = Lock()

    def reload(self) -> Program:
        with self._lock:
            previous = self.last_good._ast if self.last_good else None
            try:
                ast = Compiled.load(self.root, self._entry, previous)
            except ValueError as exc:
                raise CompileError(json.loads(str(exc))) from None
            if ast is not None:
                program = Program.__new__(Program)
                program._ast = ast
                self.last_good = program
            return self.last_good

    def render_json(self, template, /, *args, **kwargs):
        return self.reload().render_json(template, *args, **kwargs)

    def render(self, template, /, *args, **kwargs):
        return self.reload().render(template, *args, **kwargs)

    async def render_async(self, template, /, *args, **kwargs):
        return await asyncio.to_thread(self.render, template, *args, **kwargs)


from .discord import Adapter, JsonTransport

__all__ += ["Adapter", "JsonTransport"]
