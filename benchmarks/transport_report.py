"""Generate Markdown from transport.py JSONL output."""
import json
from pathlib import Path
from statistics import median

rows = [json.loads(line) for line in Path("transport.jsonl").read_text().splitlines()]
print("| SDK | Нагрузка | Adapter | dict | Rust bytes | Выигрыш к Adapter | Выигрыш к dict |")
print("|---|---|---:|---:|---:|---:|---:|")
for sdk in ("py-cord", "disnake", "discord.py"):
    for load in ("Mix", "L1", "L2", "L3", "L4"):
        def time_for(mode):
            values = [r for r in rows if (r["sdk"], r["load"], r["mode"]) == (sdk, load, mode)]
            assert sorted(r["seed"] for r in values) == list(range(1, 8))
            return median(r["ms"] for r in values)

        a, b, c = map(time_for, ("sdk", "dict", "rust"))
        print(f"| {sdk} | {load} | {a:.2f} | {b:.2f} | {c:.2f} | {1-c/a:.1%} | {1-c/b:.1%} |")
