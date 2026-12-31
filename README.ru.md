[English](README.md) · **Русский**

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset=".github/logo-dark.svg">
    <img alt="DC Lang" width="360" src=".github/logo-light.svg">
  </picture>
</p>

# DC Lang · Python

[Бенчмарк рендера](benchmarks/)

Компиляция UTF-8 шаблонов через Rust-ядро. Нужен CPython 3.10+ с GIL. Для рендера Discord SDK не требуется. Установите wheel из релиза или после публикации на PyPI используйте вторую команду.

[GitHub Releases](https://github.com/Discord-Components-Lang/dc-lang-python/releases)

```sh
python -m pip install ./dc_lang-0.3.0-*.whl
python -m pip install dc-lang==0.3.0
```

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

Выберите одно дополнение, например `python -m pip install 'dc-lang[discordpy]==0.3.0'` из PyPI. Для discord.py и py-cord нужны разные виртуальные окружения из-за общего имени discord. У SDK могут быть более высокие требования к версии Python.

| Adapter | Extra | SDK | Передача |
|---|---|---|---|
| [discord.py](https://discordpy.readthedocs.io/en/stable/interactions/api.html) | discordpy | 2.7.1 | LayoutView |
| [py-cord](https://docs.pycord.dev/en/master/_modules/discord/ui/view.html) | pycord | 2.8.1 | DesignerView |
| [disnake](https://docs.disnake.dev/en/stable/api/messages.html) | disnake | 2.12.2 | UIComponent |
| [nextcord](https://docs.nextcord.dev/en/stable/whats_new.html) | nextcord | 3.2.0 | View + flags / components |
| [hikari](https://docs.hikari-py.dev/en/stable/reference/hikari/interactions/base_interactions/) | hikari | 2.7.0 | ComponentBuilder |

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

[Examples](https://github.com/Discord-Components-Lang/dc-lang-examples) · [Apache 2.0](LICENSE)

## Сборка

Клонируйте dc-lang-rust v0.3.0 рядом с этим репозиторием. В sdist ядро уже включено. Для сборки из исходников необходим Rust 2024 с поддержкой let chains.

```sh
python -m pip install maturin pytest
maturin build --release --locked --sdist
python -m pip install target/wheels/*.whl
python -m pytest tests
```

## Импорт JSON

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
