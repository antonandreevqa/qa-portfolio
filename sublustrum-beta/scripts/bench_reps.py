"""Цифры замера по каждому повтору и фазе (как в тикете): заиканий в минуту, худший кадр, 1% low.

  py -3 scripts/bench_reps.py sessions/<id>/bench [вариант ...]

Заикание — кадр дольше max(25 мс, 3 × медиана фазы); по 1 с с краёв фазы отрезано (как bench_report.py).
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bench_report import phases_of  # noqa: E402
from frames import in_window, load_frames, phase_window, window_stats  # noqa: E402


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    root = Path(sys.argv[1])
    only = set(sys.argv[2:])
    print("| Вариант | Повтор | Фаза | FPS | Заиканий/мин | Худший, мс | 1% low |")
    print("|---|---|---|---|---|---|---|")
    for vdir in sorted(p for p in root.iterdir() if p.is_dir() and (p / "phases.jsonl").exists()):
        if only and vdir.name not in only:
            continue
        phases, _ = phases_of(vdir)
        frames = load_frames(vdir)
        for ph in phases:
            ms = [f["ms"] for f in in_window(frames, *phase_window(ph["start"], ph["end"]))]
            s = window_stats(ms)
            if s:
                print(f"| {vdir.name} | {ph['rep']} | {ph['phase']} | {s['fps']} | {s['hitches_per_min']} | "
                      f"{s['max_ms']} | {s['low1_fps']} |")
            else:
                print(f"| {vdir.name} | {ph['rep']} | {ph['phase']} | нет кадров | | | |")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
