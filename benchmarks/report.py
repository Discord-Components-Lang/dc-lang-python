"""Rebuild CSV and standalone HTML from raw.jsonl without importing an SDK."""

import csv
import json
from html import escape
from math import ceil
from pathlib import Path
from statistics import mean, median

from worker import LOADS, MODES, SDKS

meta, *rows = map(json.loads, Path("raw.jsonl").read_text().splitlines())
reps = meta["repeats"]
n = meta["iterations"]
assert len(rows) == len(MODES) * len(LOADS) * reps * 2
labels = {"": "Нативно", "cold": "DC без кэша", "hot": "DC с кэшем"}
colors = {"": "#4c61cb", "cold": "#a63d66", "hot": "#167765"}
summary = []
ranges = {}
for load in LOADS:
    for mode in MODES:
        sdk, _, cache = mode.partition(":")
        timing, mem = [
            [r for r in rows if (r["mode"], r["load"], r["kind"]) == (mode, load, k)]
            for k in ("time", "memory")
        ]
        for group in (timing, mem):
            assert sorted(r["rep"] for r in group) == list(range(reps))
            for r in group:
                if cache:
                    assert (r["compiles"], r["hits"], r["entries"]) == (
                        (n, 0, 0)
                        if cache == "cold"
                        else (0, n, 4 if load == "Mix" else 1)
                    )
        assert all(len(r["ns"]) == n for r in timing)
        samples = sorted(t for r in timing for t in r["ns"])
        p50 = median(samples) / 1000
        rss = median(r["peak"] for r in mem) / 1024
        if not cache:
            baseline, base_rss = p50, rss
            if sdk == "py-cord":
                pycord, pycord_rss = p50, rss
        ranges[load, mode] = (
            [median(r["ns"]) / 1000 for r in timing],
            [r["peak"] / 1024 for r in mem],
        )
        summary.append(
            {
                "load": load,
                "mode": mode,
                "p50_us": p50,
                "p95_us": samples[ceil(0.95 * len(samples)) - 1] / 1000,
                "time_vs_native": p50 / baseline,
                "time_vs_pycord": p50 / pycord,
                "msg_s": round(1e9 / mean(samples)),
                "first_us": median(r["first"] for r in timing) / 1000,
                "base_mib": median(r["base"] for r in mem) / 1024,
                "warm_mib": median(r["warm"] for r in mem) / 1024,
                "peak_mib": rss,
                "peak_vs_native": rss / base_rss,
                "peak_vs_pycord": rss / pycord_rss,
                "delta_mib": median(r["peak"] - r["base"] for r in mem) / 1024,
            }
        )

with open("summary.csv", "w") as f:
    writer = csv.DictWriter(f, fieldnames=summary[0].keys(), lineterminator="\n")
    writer.writeheader()
    writer.writerows(summary)


def chart(index, title):
    limit = ceil(max(max(pair[index]) for pair in ranges.values()) / 5) * 5

    def x(v):
        return 168 + v * 312 / limit

    parts = [
        f'<svg viewBox="0 0 510 1200" role="img" aria-label="{title}"><title>{title}</title>'
    ]
    for i in range(6):
        v = i * limit // 5
        parts.append(
            f'<path d="M{x(v)} 24v1160" stroke="#d7dce5"/><text x="{x(v)}" y="16" text-anchor="middle">{v}</text>'
        )
    for i, load in enumerate(LOADS):
        y = 42 + i * 232
        parts.append(f'<text x="0" y="{y}" font-weight="700">{load}</text>')
        for mode in MODES:
            sdk, _, cache = mode.partition(":")
            if not cache:
                y += 5
                parts.append(f'<text x="0" y="{y + 46}" font-weight="600">{sdk}</text>')
            vals = ranges[load, mode][index]
            y += 21
            parts.append(
                f'<text x="73" y="{y + 4}">{labels[cache]}</text>'
                f'<rect x="168" y="{y - 5}" width="{x(median(vals)) - 168}" height="10" rx="2" fill="{colors[cache]}"/>'
                f'<path d="M{x(min(vals))} {y}H{x(max(vals))}" stroke="#151a30" stroke-width="2"/>'
            )
            for val in vals:
                parts.append(
                    f'<circle cx="{x(val)}" cy="{y}" r="3" stroke="white" fill="#12172b"><title>{val:.2f}</title></circle>'
                )
    return f"<section><h2>{title}</h2>" + "".join(parts) + "</svg></section>"


def table(title, cols):
    html = f'<h2>{title}</h2><div class="scroll"><table><thead><tr><th>Тест</th><th>SDK</th><th>Метод</th>'
    html += "".join(f"<th>{v}</th>" for v in cols.values()) + "</tr></thead><tbody>"
    for row in summary:
        sdk, _, cache = row["mode"].partition(":")
        html += f"<tr><th>{row['load']}</th><td>{sdk}</td><td>{labels[cache]}</td>"
        for k in cols:
            val = row[k]
            html += (
                f"<td>{val:,.2f}</td>" if isinstance(val, float) else f"<td>{val}</td>"
            )
        html += "</tr>"
    return html + "</tbody></table></div>"


repo = "https://github.com/Discord-Components-Lang/dc-lang-python"
base = repo + "/tree/main/benchmarks"


def comparison():
    mix = {row["mode"]: row for row in summary if row["load"] == "Mix"}
    lines = []
    for sdk in SDKS:
        native, cold, hot = [mix[sdk + suffix] for suffix in ("", ":cold", ":hot")]
        lines.append(
            f"<tr><th>{sdk}</th><td>{native['p50_us']:.2f}</td>"
            f"<td>{cold['p50_us']:.2f}</td><td>{hot['p50_us']:.2f}</td>"
            f"<td>{hot['time_vs_native'] - 1:+.1%}</td></tr>"
        )
    return "".join(lines)


Path("benchmark.html").write_text(f"""<!doctype html>
<html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>DC Lang · Рендер сообщений в Python</title>
<style>
*{{box-sizing:border-box}} body{{margin:auto;max-width:1100px;padding:4vw 3vw;color:#18203a;background:#fafbff;font:16px/1.55 system-ui}}
nav{{display:flex;flex-wrap:wrap;gap:1em}}a{{color:#354bb3;text-underline-offset:4px}}h1{{font-size:clamp(30px,5vw,56px);line-height:1.04;letter-spacing:-.04em}}
p{{max-width:80ch}}.lead{{font-size:1.22em}}.plots{{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,390px),1fr));gap:2em}}
svg{{width:100%;font-size:13px;fill:#18203a}}.scroll{{overflow:auto}}table{{border-collapse:collapse;width:100%;white-space:nowrap;font-variant-numeric:tabular-nums}}
td,th{{text-align:right;padding:.45em .7em}}th:first-child,.scroll td:nth-child(2),.scroll th:nth-child(2),.scroll td:nth-child(3),.scroll th:nth-child(3){{text-align:left}}
.scroll tbody tr:nth-child(3n+1){{border-top:2px solid #bcc6e0}}.scroll tbody tr:nth-child(3n){{background:#eceaff}}.scroll tbody tr:nth-child(9n+1){{border-top:3px solid #6f7a9a}}tr:hover{{background:#edf3ff}}
</style>
<nav><a href="https://dcl.ynovka.ru/#docs/python-java">DC Lang / Python</a>
<a href="{base}">Код и методика</a><a href="{repo}/blob/main/benchmarks/raw.jsonl">JSONL</a>
<a href="{repo}/blob/main/benchmarks/summary.csv">CSV</a></nav>
<h1>Рендер сообщений в Python</h1>
<p>31 декабря 2026 · DC Lang 0.3.0 · py-cord 2.8.1 · disnake 2.12.2 · discord.py 2.7.1</p>
<p class="lead">Три SDK, каждый в трёх режимах. Сравнение охватывает 45 сочетаний метода и нагрузки.</p>
<h2>Смешанная нагрузка · медиана, мкс</h2>
<div style="overflow:auto"><table><thead><tr><th>SDK</th><th>Нативно</th><th>DC без кэша</th><th>DC с кэшем</th><th>С кэшем к нативному</th></tr></thead>
<tbody>{comparison()}</tbody></table></div>
<p>Минус означает сокращение времени, плюс — увеличение относительно нативных классов той же библиотеки.</p>
<p>Измерен путь от готовых параметров до словаря webhook с флагом Components V2, без HTTP и кодирования итогового JSON.
L1 — текст, L2 добавляет две кнопки, L3 содержит секцию с миниатюрой и меню в контейнере.
L4 выводит три команды с игроками, галереями и условной подписью. Mix поровну чередует четыре уровня в фиксированном перемешанном порядке.</p>
<div class="plots">{chart(0, "Медиана времени, мкс")}{chart(1, "Пик RSS, МиБ")}</div>
<p>Каждая точка соответствует отдельному процессу. Совпадающие точки перекрываются.
Полоса показывает медиану пяти повторов, линия соединяет крайние значения. В таблице время объединяет все {n * reps} сообщений каждой ячейки. Столбцы × сравнивают показатель с нативным режимом того же SDK при той же нагрузке. В CSV также есть сравнение с нативным py-cord.</p>
{table("Время на сообщение, мкс", {"p50_us": "p50", "p95_us": "p95", "time_vs_native": "p50 ×", "msg_s": "сообщ./с", "first_us": "Первый"})}
<p>Первый вызов измерен после импорта, до прогрева. Сообщения в секунду рассчитаны по среднему времени. В Mix первый вызов представляет только один уровень.</p>
{table("Память процесса, МиБ", {"base_mib": "База", "warm_mib": "Прогрев", "peak_mib": "Пик", "peak_vs_native": "Пик ×", "delta_mib": "Пик − база"})}
<p>Медианы отдельных прогонов памяти. Прогрев включает объекты SDK и аллокаторы вместе с кэшем программ, поэтому разница RSS не даёт точного размера AST. Пик включает прогрев и нативную память Rust.</p>
<h2>Условия сравнения</h2>
<p>{escape(meta["cpu"])} · {escape(meta["os"])} · CPython {meta["versions"]["py-cord"][0].split()[0]}.
После первого вызова выполнено {meta["warmup"]} прогревочных и {n} измеряемых вызовов на процесс. Seed {meta["seed"]}.
Результаты относятся к этой машине и этим входам. Адаптер DC Lang создаёт представление на базе DesignerView у py-cord и LayoutView у discord.py. У disnake он оборачивает компоненты в UIComponent. Обработчики интеракций не запускались.</p>
<p>Сверены 16 сообщений с нормализацией числовых ID и стандартных значений. Счётчики проверяют каждую компиляцию и попадание в кэш.
Расширенная проверка collapsible и overflow_menu — N/A для трёх закреплённых SDK. <a href="{base}#sdk">Исходники и PR</a>.</p></html>
""")
