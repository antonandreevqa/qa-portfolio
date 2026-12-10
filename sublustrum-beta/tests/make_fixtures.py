# -*- coding: utf-8 -*-
"""Синтетические эталонные данные для tests/: кадры PresentMon, лог MangoHud, фазы замера.

  python3 tests/make_fixtures.py

Детерминированно (свой генератор, без random): повторный запуск даёт те же файлы.
Заикания стоят в известных местах, поэтому ответы тестов можно проверить руками.
"""
from __future__ import annotations

import json
import os
import time
from datetime import datetime, timedelta
from pathlib import Path

os.environ["TZ"] = "Asia/Nicosia"  # имена pmcap и MangoHud — местное время; тесты ставят ту же зону
time.tzset()
FIX = Path(__file__).resolve().parent / "fixtures"
T0 = datetime(2026, 12, 2, 18, 24, 43).astimezone()


def jitter(i):
    return ((i * 7919) % 13 - 6) * 0.05  # ±0,3 мс, без random


def session_frames():
    """60 с при ~120 к/с. Заикания: 40 мс (cpu) на 10 с, 30 мс + 35 мс подряд (одно событие) на 20 с,
    120 мс (gpu) на 30 с, 700 мс (загрузка) на 45 с."""
    spikes = {10.0: (40.0, 36.0, 5.0), 20.0: (30.0, 27.0, 5.0), 20.05: (35.0, 32.0, 5.0),
              30.0: (120.0, 10.0, 110.0), 45.0: (700.0, 650.0, 20.0)}
    rows, t, i = [], 0.0, 0
    pending = sorted(spikes)
    while t < 60.0:
        if pending and t >= pending[0]:
            ms, cpu, gpu = spikes[pending.pop(0)]
        else:
            ms = 8.33 + jitter(i)
            cpu, gpu = 4.0, 6.0
        t += ms / 1000
        rows.append((t, ms, cpu, gpu))
        i += 1
    return rows


def write_pmcap(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as fh:
        fh.write("Application,ProcessID,TimeInSeconds,MsBetweenPresents,MsCPUBusy,MsGPUBusy,PSOCompileCount\n")
        for t, ms, cpu, gpu in rows:
            fh.write("Sublustrum.exe,1234,{0:.6f},{1:.3f},{2:.3f},{3:.3f},0\n".format(t, ms, cpu, gpu))


def bench_frames():
    """Три фазы по 20 с: still — ровно 100 к/с; pan — каждые 0,5 с кадр 60 мс; walk — каждые 2 с кадр 30 мс."""
    rows, phases, t, i = [], [], 0.0, 0
    for name, every, spike in (("still", None, None), ("pan", 0.5, 60.0), ("walk", 2.0, 30.0)):
        start = t
        nxt = start + every if every else None
        while t < start + 20.0:
            if nxt is not None and t >= nxt:
                ms = spike
                nxt += every
            else:
                ms = 10.0 + jitter(i)
            t += ms / 1000
            rows.append((t, ms, 3.0, 7.0))
            i += 1
        phases.append({"rep": 1, "phase": name, "start": (T0 + timedelta(seconds=start)).isoformat(),
                       "end": (T0 + timedelta(seconds=t)).isoformat()})
    return rows, phases


def mangohud(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as fh:
        fh.write("os,cpu,gpu,ram,kernel,driver,cpuscheduler\nCachyOS,AMD Ryzen AI 9 HX 370,Radeon 890M,62,7.3,Mesa,\n")
        fh.write("fps,frametime,cpu_load,gpu_load,cpu_temp,gpu_temp,elapsed\n")
        for t, ms, _cpu, _gpu in rows:
            fh.write("{0:.1f},{1:.3f},30,60,55,50,{2}\n".format(1000 / ms, ms, int(t * 1e9)))


def main():
    stamp = T0.strftime("%y%m%d-%H%M%S")
    write_pmcap(FIX / "session" / "video" / "pmcap-Sublustrum.exe-{0}.csv".format(stamp), session_frames())
    rows, phases = bench_frames()
    write_pmcap(FIX / "bench" / "base" / "pmcap-Sublustrum.exe-{0}.csv".format(stamp), rows)
    (FIX / "bench" / "base" / "phases.jsonl").write_text("".join(json.dumps(p) + "\n" for p in phases), encoding="utf-8")
    mangohud(FIX / "mangohud" / "Sublustrum_{0}.csv".format(T0.strftime("%Y-%m-%d_%H-%M-%S")), rows)
    (FIX / "smoke_phases.json").write_text(json.dumps(phases, indent=1) + "\n", encoding="utf-8")
    print("ok", FIX)


if __name__ == "__main__":
    main()
