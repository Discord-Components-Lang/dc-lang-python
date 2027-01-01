<div align="center">
  <p><a href="README.ru.md">Русский</a> · <strong>English</strong></p>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="../.github/logo-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="../.github/logo-light.svg">
    <img alt="DC Lang" src="../.github/logo-light.svg" width="420">
  </picture>
  <p>Python · Components V2 rendering benchmarks, 31 December 2026.</p>
</div>

<div align="center">

[![DC Lang-0.6.0](https://img.shields.io/badge/DC_Lang-0.6.0-5865f2)](https://github.com/Discord-Components-Lang/.github/blob/main/spec/index.md) [![Apache 2.0](https://img.shields.io/badge/license-Apache--2.0-286a92)](../LICENSE)

<a href="#mix-median-in-microseconds">Mix median in microseconds</a> · <a href="#reproduce">Reproduce</a> · <a href="#workloads">Workloads</a> · <a href="#sdk">SDK</a>
</div>

---

[Charts](https://dcl.ynovka.ru/benchmark.html) · [CSV](summary.csv) · [JSONL](raw.jsonl) · [Implementations](render.py)

All 45 combinations of three libraries, three modes and five workloads were measured in one run. Compare the [first 25 cases](https://github.com/Discord-Components-Lang/dc-lang-python/tree/b3284e4bf8b53a1c0dd5477d679d05074889ac94/benchmarks) separately. These timings include SDK object construction and serialization. They cannot isolate Rust performance.

## Mix median in microseconds

| SDK | Native | DC cold | DC hot | Hot vs native |
|---|---:|---:|---:|---:|
| py-cord | 71.15 | 61.10 | 41.77 | −41.3% |
| disnake | 28.11 | 73.38 | 53.47 | +90.2% |
| discord.py | 20.47 | 63.64 | 43.81 | +114.0% |

Caching helps all three adapters on this machine. Native disnake and discord.py win at every level. Cached DC Lang beats native py-cord on L2–L4 and Mix. Native py-cord wins on L1.

## Reproduce

Run `python3 report.py` in benchmarks to validate counts, repeats, series lengths, hits and compilations and rebuild the tables and standalone page. New measurements overwrite files. Use a clean Linux checkout with /proc/self/clear_refs access, Rust, uv and taskset. Start in dc-lang-python beside dc-lang-rust v0.3.0 (71cd005f48a32a38370e4733257e5e14ed118b45).

```bash
set -eu
uvx --python 3.12.16 maturin==1.17.3 build --release --locked -o dist
root=$(mktemp -d)
for sdk in py-cord disnake discord.py; do
  uv venv --python 3.12.16 "$root/$sdk"
  uv pip install --python "$root/$sdk" -c benchmarks/constraints.txt "$sdk" pytest dist/*.whl
  DCL_SDK=$sdk "$root/$sdk/bin/python" -m pytest tests
done
cd benchmarks
taskset -c 4 python3 run.py "$root"
python3 report.py
```

Choose an allowed core if CPU 4 is unavailable. Use Python without -O. For a smoke test run `"$root/py-cord/bin/python" worker.py py-cord` in benchmarks. Repeat with disnake and discord.py as in CI. Each checks both DC modes and native output. The JSONL header records packages, CPython, kernel, RAM and affinity. Local dc-lang 0.3.0, maturin 1.17.3, powersave governor. CPU frequency and background work affect results.

## Workloads

inputs.py generates four sets of four inputs including Unicode and quotes. Sizes use compact normalized UTF-8 JSON. Counts include typed accessories.

| Level | Contents | Components | Bytes |
|---|---|---:|---:|
| L1 | Greeting | 1 | 85–89 |
| L2 | Greeting, row and two buttons | 4 | 240–244 |
| L3 | Container, section, text, thumbnail, row and two-option menu | 6 | 376–380 |
| L4 | Three Summary calls, each with a heading, optional caption, four players and two-image gallery | 22–23 | 1196–1241 |

Mix repeats a fixed shuffle of 16 inputs 100 times (`random.Random(3106).shuffle`), 400 messages per level. Individual levels repeat four inputs 400 times.

## Measurement boundaries

- Native py-cord generated expected.json. Each path checks all inputs twice before timing. Compare webhook.handle_message_parameters(...).payload with flags=32768 and tts=false. Normalize generated IDs (missing, null, zero or sequential), null description and accent_color, false disabled, spoiler and default, true required and unit min_values/max_values. Preserve array order, custom_id, content and URLs. No Discord API calls.
- UI factories build fresh SDK objects. Native paths use DesignerView, LayoutView or a disnake component list. DC Lang uses Program (cold) or LRU compile (hot), render and Adapter._message. The adapter subclasses DesignerView or LayoutView per call or wraps top-level disnake components with a UIComponent subclass. Includes JSON conversions across the Rust boundary. Excludes HTTP encoding, file reads and input preparation.
- Five repeats rotate by two positions. Each process runs one first call, 160 warmups and 1600 timed calls. GC stays enabled with explicit collections before first call and after warmup. A Compiled constructor counter adds one Python call per compilation. Check 1600 compilations or 1600 hits without misses. The initially empty LRU retains one program or four for Mix.
- JSONL first and ns use perf_counter_ns. Pool 8000 observations for median, nearest-rank p95 and reciprocal mean throughput. First is the median of five first calls without interpreter startup. CSV *_vs_native compares p50 and peak RSS with native for the same SDK, *_vs_pycord with native py-cord at that level. Unmarked modes are native, :cold uncached, :hot warm.
- Separate memory processes omit the timing array. Base and warm use VmRSS after loading and after warmup with GC. Peak uses VmHWM reset before baseline, in KiB. Report medians in MiB with paired differences. Allocator behavior, shared pages and Linux counters prevent isolating cache size.

## SDK

Merged Components V2 support and proposed extensions at measurement time. Hashes identify merge or branch head commits.

| SDK | Base | overflow_menu | collapsible |
|---|---|---|---|
| py-cord 2.8.1 | [#2707](https://github.com/Pycord-Development/pycord/pull/2707) a5aa21f38adce05d2bb722a2841e7afae317a89c | [#3489](https://github.com/Pycord-Development/pycord/pull/3489) [4cfaaac5a29ee1f7884d9522dada2407221b578a](https://github.com/Pycord-Development/pycord/tree/4cfaaac5a29ee1f7884d9522dada2407221b578a) | [#3500](https://github.com/Pycord-Development/pycord/pull/3500) [02b0fb5cd5df7e4d0fabd6545e7990a75a0304d1](https://github.com/Pycord-Development/pycord/tree/02b0fb5cd5df7e4d0fabd6545e7990a75a0304d1) |
| disnake 2.12.2 | [#1294](https://github.com/DisnakeDev/disnake/pull/1294) df5824e6dcf60f86c414e9b8445243e7839ce85b | [#1649](https://github.com/DisnakeDev/disnake/pull/1649) [eec33b4ef1e70d1596e4e3e7e844b49b722a51aa](https://github.com/DisnakeDev/disnake/tree/eec33b4ef1e70d1596e4e3e7e844b49b722a51aa) | [#1652](https://github.com/DisnakeDev/disnake/pull/1652) [0a52b8b9c973ad03481664630845379548a52701](https://github.com/DisnakeDev/disnake/tree/0a52b8b9c973ad03481664630845379548a52701) |
| discord.py 2.7.1 | [#10166](https://github.com/Rapptz/discord.py/pull/10166) 50caa3c82cf44eb5c9a2784f5d00ec2de7d51929 | [#10563](https://github.com/Rapptz/discord.py/pull/10563) [fcfc0ebaabd375dcde1271b349c417fa6a0704b2](https://github.com/Soheab/discord.py/tree/fcfc0ebaabd375dcde1271b349c417fa6a0704b2) | [#10574](https://github.com/Rapptz/discord.py/pull/10574) [f45322441cbc0bdd7f071cc507749f601e278af9](https://github.com/Soheab/discord.py/tree/f45322441cbc0bdd7f071cc507749f601e278af9) |

Releases support L1–L4. The extended native test is **N/A** across SDKs. py-cord branches add ui/overflow.py and ui/collapsible.py with tests. disnake adds separate menu, item and collapsible classes with UI tests. Separate Soheab PRs add ui/overflow_menu and collapsible classes. Branch code was not executed. Passing raw dictionaries through an adapter cannot establish native support.
