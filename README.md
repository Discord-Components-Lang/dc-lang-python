<div align="center">
  <p><a href="README.ru.md">Русский</a> · <strong>English</strong></p>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset=".github/logo-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset=".github/logo-light.svg">
    <img alt="DC Lang" src=".github/logo-light.svg" width="420">
  </picture>
  <p>Render .dc templates in Python using the Rust compiler.</p>
</div>

<div align="center">

[![release-v0.3.0](https://img.shields.io/badge/release-v0.3.0-5865f2)](https://github.com/Discord-Components-Lang/dc-lang-python/releases/tag/v0.3.0) [![Apache 2.0](https://img.shields.io/badge/license-Apache--2.0-286a92)](LICENSE)

<a href="#quick-start">Quick start</a> · <a href="#discord">Discord</a> · <a href="#build">Build</a> · <a href="#modules">Modules</a>
</div>

---

## Quick start

Use CPython 3.10+ with the GIL in a virtual environment. Download one wheel for your platform from [GitHub Releases](https://github.com/Discord-Components-Lang/dc-lang-python/releases/tag/v0.3.0). Run in the download directory. Rendering works without a Discord SDK.

```sh
python -m pip install ./dc_lang-0.3.0-*.whl
```

[Render benchmarks](benchmarks/README.md)

```python
import dc_lang as dc

source = 'message Hi(name: String) { text("Hello, $name!") }'
print(dc.render(source, "Hi", name="Ada"))
program = dc.compile(source)
assert program.render("Hi", {"name": "李"}) == program.render("Hi", ["李"])
assert program.render("Hi", "Ada")["flags"] == 32768
```

Pass JSON-compatible values. A single dict supplies named inputs, a single list or tuple supplies positional inputs. Wrap a single struct or list in a named argument or an outer list. Do not mix styles. CompileError.diagnostic includes code, message and zero-based start/end (UTF-8 byte, line, UTF-16 character and Unicode column). RenderError reports missing arguments and type errors.

compile caches 128 sources. clear_cache() releases cache references. TemplateFile reads the file on each render and recompiles changed content. A bad edit raises CompileError and leaves file.last_good available. Use render_async on the module, program or file to move I/O and rendering to a worker thread.

## Discord

Install one SDK alongside the wheel, e.g. `python -m pip install discord.py==2.7.1`. Use separate virtual environments for discord.py and py-cord because both import as discord. SDKs can require newer Python versions.

| Adapter | Extra | SDK | Transport |
|---|---|---|---|
| [discord.py](https://discordpy.readthedocs.io/en/stable/interactions/api.html) | discordpy | 2.7.1 | LayoutView |
| [py-cord](https://docs.pycord.dev/en/master/_modules/discord/ui/view.html) | pycord | 2.8.1 | DesignerView |
| [disnake](https://docs.disnake.dev/en/stable/api/messages.html) | disnake | 2.12.2 | UIComponent |
| [nextcord](https://github.com/nextcord/nextcord/releases/tag/v3.2.0) | nextcord | 3.2.0 | View + flags / components |
| [hikari](https://docs.hikari-py.dev/en/stable/reference/hikari/interactions/base_interactions/) | hikari | 2.7.0 | ComponentBuilder |

### Sending with template=

Save the template as `templates/Ping.dc`. The bot example uses py-cord.

```dc
message Ping(name: String) {
    container { text("pong, $name!") }
}
```

```python
import os
import discord
from dc_lang import Adapter

bot = discord.Bot()
dc = Adapter("py-cord", bot, root="templates")

@bot.slash_command(name="ping")
async def ping(ctx: discord.ApplicationContext):
    await ctx.respond(template="Ping/Ping", name=ctx.author.name)

bot.run(os.environ["DISCORD_TOKEN"])
```

| SDK | Adapter | Slash command |
|---|---|---|
| py-cord | `Adapter("py-cord", bot)` | `await ctx.respond(template="Ping/Ping", name=ctx.author.name)` |
| disnake | `Adapter("disnake", bot)` | `await inter.send(template="Ping/Ping", name=inter.author.name)` |
| discord.py | `Adapter("discord.py", bot)` | `await interaction.response.send_message(template="Ping/Ping", name=interaction.user.name)` |

The path `admin/Ping/Ping` selects Ping in `templates/admin/Ping.dc`. The default root is `templates`. File and import checks run in a worker thread with automatic reload and a 128-file cache. Pass named template arguments or a single `data={...}` mapping. Use data for fields called template, ephemeral or data. Other keywords go to the template.

All three SDKs support template on `channel.send`, `message.reply`, `interaction.response.send_message`, `interaction.followup.send` and `interaction.response.send_modal`. Interaction messages accept `ephemeral=True`. Open forms as the first response with e.g. `await interaction.response.send_modal(template="Form/Feedback")`. Handle custom_id through SDK events. In py-cord ctx.respond and disnake inter.send automatically switch to followups. discord.py also supports commands.Context.send.

Passing a bot installs wrappers on SDK classes. Templates are scoped to the bot connection. Ordinary calls delegate to the SDK. Call `dc.uninstall()` to detach the bot and restore original methods after the last bot. SDK type hints do not include the new keyword.

To skip wrappers, import JsonTransport from dc_lang and use `tx = JsonTransport("discord.py")` with `await tx.respond(interaction, program, "Ping", name="Ada")`. The same pattern works with send, reply, followup and modal. Rust produces JSON and the SDK sends it. This uses SDK internals, so rerun integration tests when upgrading. [Channel benchmarks](benchmarks/transport.md).

### Adapter for rendered dictionaries

Run this example from the root of [dc-lang-examples](https://github.com/Discord-Components-Lang/dc-lang-examples).

```python
from dc_lang import TemplateFile
from dc_lang.discord import Adapter

transport = Adapter("discord.py")
welcome = TemplateFile("templates/Welcome.dc")

async def greet(interaction):
    payload = await welcome.render_async("Welcome", name="Ada")
    await transport.respond(interaction, payload, ephemeral=True)
```

All rows support send(channel, payload), reply(message, payload), respond(interaction, payload), followup(interaction, payload) and modal(interaction, payload). Only respond and followup accept ephemeral=True. Use a modal as the initial response instead of respond. Pass native SDK objects. These adapters serialize layouts only. Handle custom IDs and modal submissions in your event listeners. No attachment upload or callback registration. SDK exceptions propagate. Offline tests cover signatures and component serialization, not live Discord delivery.

[Examples](https://github.com/Discord-Components-Lang/dc-lang-examples) · [Apache 2.0](LICENSE)

## Build

Clone dc-lang-rust v0.3.0 next to this checkout. The sdist already bundles the core. Both source builds need Rust 2024 with let chains.

```sh
python -m pip install maturin pytest
maturin build --release --locked --sdist
python -m pip install target/wheels/*.whl
python -m pytest tests
```

## Import Discord JSON

```python
import dc_lang as dc
source = dc.import_json('{"flags":32768,"components":[{"type":10,"content":"Hi"}]}')
payload = dc.compile(source).render("Imported")
# Or read UTF-8 directly with dc.import_file("payload.json")
```

Local only. Messages and modals become literal templates. Generated component IDs are renumbered. Unsupported fields, invalid JSON and lossy conversions raise ValueError. [Limits and normalization](https://github.com/Discord-Components-Lang/dc-lang-rust#import-discord-json-locally) apply.


## Reusable message elements

```dc
component Greeting(user_name: String) {
    text("Hello, $user_name!")
}
message Welcome(first: String, second: String) {
    Greeting(user_name=first)
    Greeting(user_name=second)
}
```

Pass `{"first":"Ada","second":"Lin"}` to `Welcome` to produce two text elements. Components can call other components without recursion. Pass caller data explicitly. Only messages and modals appear as preview and render targets. Calls inside modals are invalid.

## Modules

Create two files in the same project. Save `shared.dc` first.

```dc
const BRAND = "DC"
struct Player { name: String }
component Greeting(player: Player) { text("$BRAND ${player.name}") }
```

`main.dc`

```dc
import { BRAND, Player, Greeting } from "./shared.dc"
message Main(player: Player) { text(BRAND) Greeting(player) }
```

```python
import dc_lang as dc
file = dc.TemplateFile("main.dc")
print(file.render("Main", player={"name": "Ada"}))
```

The root defaults to the entry directory. Set `root=` to a common parent if needed. Each reload checks transitive inputs and raises CompileError on failure, keeping the previous program in last_good. For virtual sources pass a dictionary of relative names to source strings to `dc.compile_project("main.dc", files)`.
