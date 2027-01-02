"""Offline SDK channel benchmark. Run separately in each SDK environment."""
import asyncio
import json
import random
import sys
from importlib import import_module
from time import perf_counter_ns
from types import SimpleNamespace

import dc_lang as dc
from dc_lang.discord import Adapter, JsonTransport
from worker import inputs, LOADS


class Session:
    headers = {"content-type": "application/json"}
    status = 200

    def request(self, method, url, **kwargs):
        self.last = method, url, kwargs
        return self

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        pass

    async def text(self, **kwargs):
        return '{}'

    def body(self):
        method, url, kw = self.last
        assert method == "POST" and url.endswith("/channels/123/messages")
        data = kw["data"]
        if hasattr(data, "content_type"):
            assert data.content_type == "application/json"
            data = data._value
        else:
            assert kw["headers"]["Content-Type"] == "application/json"
        body = json.loads(data)
        if "nonce" in body:
            assert body.pop("nonce").isdigit()
        return body


def setup(name):
    adapter = Adapter(name)
    transport = JsonTransport(name)
    sdk = adapter.sdk
    http = import_module(sdk.__name__ + ".http").HTTPClient(loop=asyncio.get_running_loop())
    session = Session()
    http._HTTPClient__session = session
    http._global_over = asyncio.Event()
    http._global_over.set()

    class Channel:
        id = 123
        send = sdk.abc.Messageable.send
        _state = SimpleNamespace(http=http, allowed_mentions=None,
                                 create_message=lambda **kw: SimpleNamespace(components=[], id=1))

        async def _get_channel(self):
            return self

    channel = Channel()

    async def send(mode, case):
        _, source, data = case
        p = dc.compile(source)
        if mode == "sdk":
            return await adapter.send(channel, p.render("Card", data))
        if mode == "dict":
            return await transport.send_dict(channel, p.render("Card", data))
        return await transport.send(channel, p, "Card", data)

    return channel, session, send


async def run(name, seed):
    channel, session, send = setup(name)
    cases = inputs()
    modes = ["sdk", "dict", "rust"]
    for case in cases:
        bodies = []
        for mode in modes:
            await send(mode, case)
            bodies.append(session.body())
        assert bodies[0] == bodies[1] == bodies[2], bodies
    rng = random.Random(seed)
    for mode in modes:
        for i in range(160):
            await send(mode, cases[i % 16])
    jobs = [(level, mode) for level in LOADS for mode in modes]
    rng.shuffle(jobs)
    for level, mode in jobs:
        pool = [c for c in cases if level == "Mix" or level == f"L{c[0]}"]
        batch = [pool[i % len(pool)] for i in range(1000)]
        start = perf_counter_ns()
        for case in batch:
            await send(mode, case)
        elapsed = (perf_counter_ns() - start) / 1e6
        print(json.dumps(dict(sdk=name, seed=seed, load=level, mode=mode, ms=elapsed)))


if __name__ == "__main__":
    asyncio.run(run(sys.argv[1], int(sys.argv[2])))
