<div align="center">
  <p><strong>Русский</strong> · <a href="README.md">English</a></p>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset=".github/logo-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset=".github/logo-light.svg">
    <img alt="DC Lang" src=".github/logo-light.svg" width="420">
  </picture>
  <p>Собирайте сообщения из шаблонов .dc в Python с помощью компилятора Rust.</p>
</div>

<div align="center">

[![release-v0.3.0](https://img.shields.io/badge/release-v0.3.0-5865f2)](https://github.com/Discord-Components-Lang/dc-lang-python/releases/tag/v0.3.0) [![Apache 2.0](https://img.shields.io/badge/license-Apache--2.0-286a92)](LICENSE)

<a href="#быстрый-старт">Быстрый старт</a> · <a href="#discord">Discord</a> · <a href="#сборка">Сборка</a> · <a href="#модули">Модули</a>
</div>

---

## Быстрый старт

Используйте виртуальное окружение CPython 3.10+ с GIL. Скачайте один wheel для своей платформы из [GitHub Releases](https://github.com/Discord-Components-Lang/dc-lang-python/releases/tag/v0.3.0). Выполните команду в каталоге загрузки. Для рендера Discord SDK не требуется.

```sh
python -m pip install ./dc_lang-0.3.0-*.whl
```

[Бенчмарк рендера](benchmarks/README.ru.md)

```python
import dc_lang as dc

source = 'message Hi(name: String) { text("Hello, $name!") }'
print(dc.render(source, "Hi", name="Ada"))
program = dc.compile(source)
assert program.render("Hi", {"name": "李"}) == program.render("Hi", ["李"])
assert program.render("Hi", "Ada")["flags"] == 32768
```

Передавайте JSON-совместимые значения. Один dict задаёт именованные параметры, один list или tuple задаёт позиционные. Для одного списка или структуры используйте именованный параметр либо внешний список. Смешивать способы нельзя. CompileError.diagnostic содержит code, message и start/end с отсчётом от нуля (байт UTF-8, строка, позиция UTF-16 и столбец Unicode). RenderError сообщает о пропущенных аргументах и ошибках типов.

compile кэширует 128 исходников. clear_cache() очищает кэш. TemplateFile читает файл при каждом рендере и перекомпилирует изменённый текст. При ошибке возникает CompileError, последняя рабочая программа доступна в file.last_good. render_async у модуля, программы и файла переносит ввод-вывод и рендер в рабочий поток.

## Discord

Рядом с wheel установите один SDK, например `python -m pip install discord.py==2.7.1`. Для discord.py и py-cord нужны разные виртуальные окружения из-за общего имени discord. У SDK могут быть более высокие требования к версии Python.

| Adapter | Extra | SDK | Передача |
|---|---|---|---|
| [discord.py](https://discordpy.readthedocs.io/en/stable/interactions/api.html) | discordpy | 2.7.1 | LayoutView |
| [py-cord](https://docs.pycord.dev/en/master/_modules/discord/ui/view.html) | pycord | 2.8.1 | DesignerView |
| [disnake](https://docs.disnake.dev/en/stable/api/messages.html) | disnake | 2.12.2 | UIComponent |
| [nextcord](https://github.com/nextcord/nextcord/releases/tag/v3.2.0) | nextcord | 3.2.0 | View + flags / components |
| [hikari](https://docs.hikari-py.dev/en/stable/reference/hikari/interactions/base_interactions/) | hikari | 2.7.0 | ComponentBuilder |

### Отправка через template=

Сохраните разметку в `templates/Ping.dc`. Пример бота использует py-cord.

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

Путь `admin/Ping/Ping` выбирает сообщение Ping из `templates/admin/Ping.dc`. Корень по умолчанию — `templates`. Адаптер проверяет файлы и импорты в рабочем потоке, кэширует до 128 файлов и подхватывает изменения. Передавайте именованные параметры или один `data={...}`. Используйте data для параметров с именами template, ephemeral или data. Остальные именованные аргументы передаются шаблону.

Во всех трёх SDK доступны `channel.send`, `message.reply`, `interaction.response.send_message`, `interaction.followup.send` и `interaction.response.send_modal` с аргументом template. Для сообщений interaction можно задать `ephemeral=True`. Для формы используйте, например, `await interaction.response.send_modal(template="Form/Feedback")` первым ответом. Обрабатывайте custom_id через события SDK. В py-cord ctx.respond и disnake inter.send автоматически переходят на followup. В discord.py также поддерживается commands.Context.send.

Передача бота в Adapter устанавливает обёртки методов классов SDK на время работы интеграции. Выбор шаблонов привязан к подключению конкретного бота. Обычные вызовы делегируются SDK. Вызов `dc.uninstall()` отключает интеграцию и после последнего бота восстанавливает методы. Статические подсказки SDK о новом аргументе не знают.

Для работы без обёрток используйте `tx = JsonTransport("discord.py")` и `await tx.respond(interaction, program, "Ping", name="Ada")` с импортом JsonTransport из dc_lang. Аналогично доступны send, reply, followup и modal. Rust формирует JSON, а HTTP-клиент SDK выполняет запрос. Транспорт зависит от внутренних методов SDK. Перед обновлением версий проверяйте интеграционные тесты. [Замеры отправки в канал](benchmarks/transport.md).

### Адаптер для готовых словарей

Запустите пример из корня [dc-lang-examples](https://github.com/Discord-Components-Lang/dc-lang-examples).

```python
from dc_lang import TemplateFile
from dc_lang.discord import Adapter

transport = Adapter("discord.py")
welcome = TemplateFile("templates/Welcome.dc")

async def greet(interaction):
    payload = await welcome.render_async("Welcome", name="Ada")
    await transport.respond(interaction, payload, ephemeral=True)
```

Для всех строк доступны send(channel, payload), reply(message, payload), respond(interaction, payload), followup(interaction, payload) и modal(interaction, payload). Только respond и followup принимают ephemeral=True. Открывайте модальное окно первым ответом вместо respond. Передавайте объекты SDK. Адаптеры сериализуют разметку. Обрабатывайте custom_id и отправку форм в обработчиках событий. Загрузка файлов и регистрация обработчиков не предусмотрены. Исключения SDK передаются вызывающему коду. Офлайн-тесты проверяют сигнатуры и сериализацию компонентов без отправки в Discord.

[Примеры](https://github.com/Discord-Components-Lang/dc-lang-examples) · [Apache 2.0](LICENSE)

## Сборка

Клонируйте dc-lang-rust v0.3.0 рядом с этим репозиторием. В sdist ядро уже включено. Для сборки из исходников необходим Rust 2024 с поддержкой let chains.

```sh
python -m pip install maturin pytest
maturin build --release --locked --sdist
python -m pip install target/wheels/*.whl
python -m pytest tests
```

## Импорт JSON

```python
import dc_lang as dc
source = dc.import_json('{"flags":32768,"components":[{"type":10,"content":"Hi"}]}')
payload = dc.compile(source).render("Imported")
# Или прочитайте UTF-8 через dc.import_file("payload.json")
```

`dc_lang.import_json(raw)` и `dc_lang.import_file("payload.json")` локально возвращают текст .dc. Для рендера используйте `dc_lang.compile(source).render("Imported")`. Поддерживаются сообщения Components V2 и формы в UTF-8 до 1 МиБ. Числовые ID компонентов назначаются заново. При ошибке JSON, неподдерживаемом поле или потере данных возникает ValueError.


## Повторное использование элементов

```dc
component Greeting(user_name: String) {
    text("Hello, $user_name!")
}
message Welcome(first: String, second: String) {
    Greeting(user_name=first)
    Greeting(user_name=second)
}
```

Передайте `{"first":"Ada","second":"Lin"}` в `Welcome`. Два вызова создают два текста. Компоненты могут вызывать друг друга без рекурсии. Передавайте данные через параметры. В превью и при отправке выбирайте сообщение или форму. Внутри формы вызовы запрещены.

## Модули

Создайте два файла в одном проекте. Сначала сохраните `shared.dc`.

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

По умолчанию корень — каталог входного файла. Задайте `root=` для общего родительского каталога. Каждый вызов проверяет содержимое всех зависимостей. При ошибке reload() выбрасывает CompileError, последняя рабочая программа доступна в last_good. Для виртуальных файлов используйте `dc.compile_project("main.dc", files)`, где files — словарь относительных путей и исходников.
