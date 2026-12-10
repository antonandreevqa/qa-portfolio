# -*- coding: utf-8 -*-
"""Три выборки macmon и печать сводки. В сессию и в git ничего не пишет."""
from __future__ import print_function

import json
import shutil
import subprocess
import sys

SCRIPT_DIR_IMPORT = __import__("pathlib").Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR_IMPORT))

import hwmon  # noqa: E402


def main():
    if not shutil.which("macmon"):
        print("macmon не найден. Команда: brew install macmon")
        return 2
    out = subprocess.check_output(
        ["macmon", "pipe", "-s", "3", "-i", "1000"],
        stderr=subprocess.DEVNULL,
        timeout=20,
    )
    samples = []
    for line in out.decode("utf-8", "replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            samples.append(json.loads(line))
        except ValueError:
            continue
    summary = hwmon.summarize(samples, 1000)
    print("выборок: {0}".format(summary["samples"]))
    for metric in summary["metrics"]:
        print("{label}: мин {min:.2f} / сред {avg:.2f} / макс {max:.2f} {unit}".format(**metric))
    for fan in summary["fans"]:
        print("{name}: {rpm_min:.0f}–{rpm_max:.0f} об/мин, предел {rpm_limit}".format(**fan))
    if summary["missing"]:
        print("нет полей: " + ", ".join(summary["missing"]))
    if summary["samples"] < 1:
        return 2
    needed = {"temp.cpu_temp_avg", "temp.gpu_temp_avg", "cpu_power", "gpu_power"}
    got = set(metric["id"] for metric in summary["metrics"])
    if not needed.issubset(got):
        print("не пришли обязательные датчики: " + ", ".join(sorted(needed - got)))
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
