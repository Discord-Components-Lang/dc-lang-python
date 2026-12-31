import json
from pathlib import Path


def icon(n):
    return f"https://cdn.discordapp.com/embed/avatars/{n}.png"


def cases(i, name):
    return [
        {"name": name},
        {"name": name},
        {"name": name, "icon": icon(i)},
        {
            "teams": [
                {
                    "name": f"{name} {j}",
                    "is_vip": (i + j) % 2 == 0,
                    "players": [f"{name}-{j}-{k}" for k in range(4)],
                    "images": [icon(j), icon(j + 1)],
                }
                for j in range(3)
            ]
        },
    ]


if __name__ == "__main__":
    Path("inputs.json").write_text(
        json.dumps(
            [cases(i, name) for i, name in enumerate(["Ира", "O'Neil", "森", 'A "B"'])],
            ensure_ascii=False,
            indent=2,
        )
        + "\n"
    )
