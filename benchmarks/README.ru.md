<div align="center">
  <p><strong>Русский</strong> · <a href="README.md">English</a></p>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="../.github/logo-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="../.github/logo-light.svg">
    <img alt="DC Lang" src="../.github/logo-light.svg" width="420">
  </picture>
  <p>Python · Замеры рендера Components V2 за 31 декабря 2026 года.</p>
</div>

<div align="center">

[![DC Lang-0.6.0](https://img.shields.io/badge/DC_Lang-0.6.0-5865f2)](https://github.com/Discord-Components-Lang/.github/blob/main/spec/index.ru.md) [![Apache 2.0](https://img.shields.io/badge/license-Apache--2.0-286a92)](../LICENSE)

<a href="#медиана-времени-в-mix-мкс">Медиана времени в Mix, мкс</a> · <a href="#воспроизведение">Воспроизведение</a> · <a href="#нагрузки">Нагрузки</a> · <a href="#sdk">SDK</a>
</div>

---

[Таблицы и графики](https://dcl.ynovka.ru/benchmark.html) · [CSV](summary.csv) · [JSONL](raw.jsonl) · [Шаблоны и реализации](render.py)

Три библиотеки × три режима × пять нагрузок = 45 ячеек. Для каждого SDK измеряется создание нативных классов, а также DC Lang через его собственный адаптер без кэша и с кэшем. Все 45 ячеек измерены заново в одной серии. [Первая серия на 25 ячеек](https://github.com/Discord-Components-Lang/dc-lang-python/tree/b3284e4bf8b53a1c0dd5477d679d05074889ac94/benchmarks) сохранена отдельно. Сравнение включает создание объектов и сериализацию SDK. Изолированную скорость Rust по этим данным оценить нельзя.

## Медиана времени в Mix, мкс

| SDK | Нативно | DC без кэша | DC с кэшем | Изменение с кэшем к нативному |
|---|---:|---:|---:|---:|
| py-cord | 71,15 | 61,10 | 41,77 | −41,3% |
| disnake | 28,11 | 73,38 | 53,47 | +90,2% |
| discord.py | 20,47 | 63,64 | 43,81 | +114,0% |

На этой машине кэш сокращает время по сравнению с повторной компиляцией для всех трёх адаптеров. Для disnake и discord.py нативный путь быстрее на каждом уровне. Для py-cord прогретый DC Lang быстрее на L2–L4 и в Mix, на L1 выигрывают нативные классы.

## Воспроизведение

Для пересборки таблиц и автономной страницы из архива достаточно выполнить в benchmarks команду `python3 report.py`. Проверяются комплектность повторов, длины серий, попадания, компиляции и число записей. Для новых замеров используйте чистую копию, результаты заменят локальные файлы. Нужны Linux с доступом к /proc/self/clear_refs, Rust, uv и taskset. Из корня dc-lang-python рядом с чистым dc-lang-rust версии v0.3.0 (71cd005f48a32a38370e4733257e5e14ed118b45) выполните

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

Если CPU 4 недоступен, выберите разрешённое ядро. Используйте обычный Python без -O. Для быстрой проверки запустите в benchmarks `"$root/py-cord/bin/python" worker.py py-cord` и аналогично disnake и discord.py. Каждый запуск проверяет нативный путь и оба режима DC Lang для выбранного SDK. CI выполняет эти проверки раздельно. Версии пакетов, CPython, ядро, RAM и affinity сохранены в первой строке JSONL. Локальная сборка dc-lang 0.3.0, maturin 1.17.3, governor powersave. Время зависит от частоты CPU и фоновой нагрузки.

## Нагрузки

Файл inputs.py создаёт inputs.json. Четыре строки по четыре варианта, включая Unicode и кавычки. Размеры указаны для компактного нормализованного JSON в UTF-8. Считаем компоненты с type, включая accessory.

| Уровень | Состав | Элементы | Байт |
|---|---|---:|---:|
| L1 | Приветствие | 1 | 85–89 |
| L2 | Приветствие, ряд, две кнопки | 4 | 240–244 |
| L3 | Контейнер, секция, текст, миниатюра, ряд, меню с двумя вариантами | 6 | 376–380 |
| L4 | Три вызова Summary, в каждом заголовок, условная подпись, четыре игрока и галерея из двух фото | 22–23 | 1196–1241 |

Mix повторяет 100 раз одну перестановку 16 входов (random.Random(3106).shuffle), по 400 сообщений каждого уровня. Отдельный уровень повторяет четыре входа 400 раз.

## Границы измерения

- Эталоны expected.json зафиксированы из нативного py-cord. До замеров каждый способ дважды проверяется на всех входах. Сравниваем словарь webhook.handle_message_parameters(...).payload с flags=32768 и tts=false. Удаляем автогенерируемые id (null, 0, отсутствуют или последовательные числа), null для description и accent_color, false для disabled, spoiler и default, true для required и единицы min_values/max_values. Порядок массивов, поля custom_id, содержимое и URL остаются. Это семантическое сравнение. Discord API не вызывается.
- Общие фабрики UI создают новые объекты соответствующего SDK на каждом вызове. py-cord использует DesignerView, discord.py LayoutView, disnake список components. DC Lang компилирует строку через Program (cold) или LRU compile (hot), затем вызывает render и Adapter._message. На каждом вызове адаптер создаёт подкласс DesignerView для py-cord или LayoutView для discord.py. У disnake он создаёт подкласс UIComponent и оборачивает каждый компонент верхнего уровня. Путь до словаря включает преобразования JSON на границе Rust, исключает финальное кодирование HTTP, чтение файлов и подготовку данных.
- Пять повторов с циклическим сдвигом порядка на две позиции за повтор. Каждый процесс выполняет первый вызов, 160 прогревочных и 1600 измеряемых. GC включён, явная сборка до первого вызова и после прогрева. Счётчик конструкторов Compiled добавляет один Python-вызов на компиляцию. Проверяем 1600 компиляций либо 1600 попаданий без промахов. Перед первым вызовом LRU пуст. После прогрева хранит одну программу или четыре для Mix.
- В JSONL first и ns в наносекундах (perf_counter_ns). p50 — медиана, p95 — ближайший ранг вверх по объединённым 8000 замерам, пропускная способность обратна среднему. Первый вызов — медиана пяти, без старта интерпретатора. В CSV столбцы *_vs_native сравнивают p50 и пики RSS с нативным режимом того же SDK, *_vs_pycord — с нативным py-cord внутри уровня. В mode отсутствие суффикса означает нативный режим, :cold — компиляцию на каждом вызове, :hot — прогретый LRU.
- Отдельные процессы памяти без массива времён. base и warm — VmRSS после загрузки и после прогрева с GC, peak — VmHWM после сброса high-water mark перед базой, всё в КиБ. В отчёте медианы в МиБ, прирост считается попарно. RSS зависит от аллокаторов, разделяемых страниц и точности счётчиков Linux. Разница между режимами не позволяет выделить байты только под кэш.

## SDK

Слитые реализации Components V2 и открытые ветки на момент проверки. Ссылки на PR ведут к коду и обсуждению, рядом указан SHA слияния или головы ветки.

| SDK | Базовая поддержка | overflow_menu | collapsible |
|---|---|---|---|
| py-cord 2.8.1 | [#2707](https://github.com/Pycord-Development/pycord/pull/2707) a5aa21f38adce05d2bb722a2841e7afae317a89c | [#3489](https://github.com/Pycord-Development/pycord/pull/3489) [4cfaaac5a29ee1f7884d9522dada2407221b578a](https://github.com/Pycord-Development/pycord/tree/4cfaaac5a29ee1f7884d9522dada2407221b578a) | [#3500](https://github.com/Pycord-Development/pycord/pull/3500) [02b0fb5cd5df7e4d0fabd6545e7990a75a0304d1](https://github.com/Pycord-Development/pycord/tree/02b0fb5cd5df7e4d0fabd6545e7990a75a0304d1) |
| disnake 2.12.2 | [#1294](https://github.com/DisnakeDev/disnake/pull/1294) df5824e6dcf60f86c414e9b8445243e7839ce85b | [#1649](https://github.com/DisnakeDev/disnake/pull/1649) [eec33b4ef1e70d1596e4e3e7e844b49b722a51aa](https://github.com/DisnakeDev/disnake/tree/eec33b4ef1e70d1596e4e3e7e844b49b722a51aa) | [#1652](https://github.com/DisnakeDev/disnake/pull/1652) [0a52b8b9c973ad03481664630845379548a52701](https://github.com/DisnakeDev/disnake/tree/0a52b8b9c973ad03481664630845379548a52701) |
| discord.py 2.7.1 | [#10166](https://github.com/Rapptz/discord.py/pull/10166) 50caa3c82cf44eb5c9a2784f5d00ec2de7d51929 | [#10563](https://github.com/Rapptz/discord.py/pull/10563) [fcfc0ebaabd375dcde1271b349c417fa6a0704b2](https://github.com/Soheab/discord.py/tree/fcfc0ebaabd375dcde1271b349c417fa6a0704b2) | [#10574](https://github.com/Rapptz/discord.py/pull/10574) [f45322441cbc0bdd7f071cc507749f601e278af9](https://github.com/Soheab/discord.py/tree/f45322441cbc0bdd7f071cc507749f601e278af9) |

В релизах доступны все элементы L1–L4. Расширенный тест с обоими дополнительными типами — **N/A** для каждого нативного SDK. В py-cord добавлены ветки с ui/overflow.py и ui/collapsible.py и тестами, в disnake отдельные классы меню, элементов и сворачиваемых блоков с тестами UI. Форк Soheab/discord.py добавляет пакет ui/overflow_menu и классы collapsible и collapsible_item в разных PR. Это отдельные несвязанные с релизной матрицей изменения. Код веток не исполнялся. Отправка произвольных словарей через адаптер не доказывает нативную поддержку.
