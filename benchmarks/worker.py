import asyncio
import gc
import json
import random
import sys
from pathlib import Path
from time import perf_counter_ns as clock

from render import renderer

SEED = 3106
WARM = 160
N = 1600
SDKS = ["py-cord", "disnake", "discord.py"]
MODES = [sdk + suffix for sdk in SDKS for suffix in ("", ":cold", ":hot")]
LOADS = ["L1", "L2", "L3", "L4", "Mix"]


def inputs():
    sources = [Path(level + ".dc").read_text() for level in LOADS[:4]]
    return [
        (i + 1, sources[i], data)
        for row in json.loads(Path("inputs.json").read_text())
        for i, data in enumerate(row)
    ]


def normalize(value):
    if isinstance(value, list):
        return [normalize(v) for v in value]
    if not isinstance(value, dict):
        return value
    defaults = {
        "disabled": False,
        "spoiler": False,
        "default": False,
        "required": True,
        "description": None,
        "accent_color": None,
        "min_values": 1,
        "max_values": 1,
    }
    return {
        k: normalize(v)
        for k, v in value.items()
        if k != "id" and (k not in defaults or v != defaults[k])
    }


def check(mode):
    render = renderer(mode)
    if ":" in mode:
        import dc_lang as dc

        dc.clear_cache()
    expected = json.loads(Path("expected.json").read_text())
    cases = inputs()
    assert len(expected) == len(cases) == 16
    for _ in range(2):
        for args, reference in zip(cases, expected):
            actual = normalize(render(*args))
            if actual != reference:
                raise ValueError((mode, args, actual, reference))
    if ":" in mode:
        info = dc.compile.cache_info()
        assert (info.hits, info.misses) == (
            (28, 4) if mode.endswith(":hot") else (0, 0)
        )
    print(mode, "OK")


def memory(field="VmRSS"):
    for line in Path("/proc/self/status").read_text().splitlines():
        if line.startswith(field + ":"):
            return int(line.split()[1])
    raise RuntimeError(field)


def measure(mode, load, kind):
    render = renderer(mode)
    batch = [args for args in inputs() if load == "Mix" or load == f"L{args[0]}"]
    if load == "Mix":
        random.Random(SEED).shuffle(batch)
    warm = batch * (WARM // len(batch))
    jobs = batch * (N // len(batch))
    result = {}
    if ":" in mode:
        import dc_lang as dc

        dc.clear_cache()
        # Observe actual extension constructors, including LRU misses.
        original = dc.Compiled
        count = 0

        def counted(source):
            nonlocal count
            count += 1
            return original(source)

        dc.Compiled = counted
    gc.collect()
    if kind == "memory":
        Path("/proc/self/clear_refs").write_text("5")
        result["base"] = memory()
    start = clock()
    render(*batch[0])
    first = clock() - start
    for args in warm:
        render(*args)
    gc.collect()
    if ":" in mode:
        before = count
        info = dc.compile.cache_info()
        assert before == (
            1 + WARM if mode.endswith(":cold") else len({a[0] for a in batch})
        )
    if kind == "memory":
        result["warm"] = memory()
        for args in jobs:
            render(*args)
        result["peak"] = memory("VmHWM")
    else:
        samples = []
        for args in jobs:
            start = clock()
            render(*args)
            samples.append(clock() - start)
        result.update(ns=samples, first=first)
    if ":" in mode:
        end = dc.compile.cache_info()
        result.update(
            compiles=count - before, hits=end.hits - info.hits, entries=end.currsize
        )
        assert (count - before, end.hits - info.hits, end.misses - info.misses) == (
            (N, 0, 0) if mode.endswith(":cold") else (0, N, 0)
        )
    print(json.dumps(result))


async def main(mode, *args):
    if not args:
        assert mode in SDKS
        for variant in MODES:
            if variant.partition(":")[0] == mode:
                check(variant)
    else:
        measure(mode, *args)


if __name__ == "__main__":
    asyncio.run(main(*sys.argv[1:]))
