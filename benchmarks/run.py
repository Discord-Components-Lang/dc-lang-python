import itertools
import json
import os
import platform
import subprocess
import sys
from pathlib import Path

from worker import LOADS, MODES, SDKS, SEED, WARM, N

root = Path(sys.argv[1]).absolute()
os.chdir(Path(__file__).parent)
os.environ["PYTHONHASHSEED"] = "0"


def python(mode):
    return root / mode.partition(":")[0] / "bin/python"


versions = {}
for mode in SDKS:
    subprocess.run([python(mode), "worker.py", mode], check=True)
    versions[mode] = json.loads(
        subprocess.check_output(
            [
                python(mode),
                "-c",
                "import sys,json,importlib.metadata as m; print(json.dumps([sys.version,{d.name:d.version for d in m.distributions()}]))",
            ]
        )
    )
assert len({v[0] for v in versions.values()}) == 1
meta = {
    "versions": versions,
    "os": platform.platform(),
    "cpu": next(
        line.split(":")[1].strip()
        for line in Path("/proc/cpuinfo").read_text().splitlines()
        if line.startswith("model name")
    ),
    "ram": Path("/proc/meminfo").read_text().splitlines()[0],
    "affinity": sorted(os.sched_getaffinity(0)),
    "iterations": N,
    "warmup": WARM,
    "seed": SEED,
    "repeats": 5,
}
with open("raw.jsonl", "w") as out:
    print(json.dumps(meta), file=out)
    for rep, kind, load in itertools.product(range(5), ["time", "memory"], LOADS):
        print(rep, kind, load, flush=True)
        shift = 2 * rep
        for mode in MODES[shift:] + MODES[:shift]:
            data = subprocess.check_output(
                [python(mode), "worker.py", mode, load, kind]
            )
            print(
                json.dumps(
                    dict(rep=rep, kind=kind, load=load, mode=mode, **json.loads(data))
                ),
                file=out,
                flush=True,
            )
