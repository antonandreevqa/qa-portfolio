"""Разбор заиканий сессии по CSV PresentMon (+ лог потоков CPU и отметки).

Вход: sessions/<id>/video/pmcap-*.csv (без -stats), cpu-threads.csv, marks.jsonl, procs.json (окна замера).
Выход: video/hitches.json и печать сводки.

Заикание — кадр, у которого MsBetweenPresents больше max(25 мс, 3 x медиана соседних 240 кадров)
(frames.rolling_hitches — общее правило пака, см. frames.py).
Подряд идущие заикания ближе 1 с — одно событие. Причина кадра:
  pso — в кадре компилировались шейдеры (PSOCompileCount > 0 или MsPSOCompileTime > 0);
  cpu — MsCPUBusy >= 60 % длины кадра; gpu — MsGPUBusy >= 60 %; иначе wait (ожидание, ни то ни другое).
Событие длиннее 500 мс помечается load — похоже на загрузку сцены, а не на заикание.
"""
from __future__ import annotations

import argparse
import bisect
import csv
import json
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

from frames import LOAD_MS, f, load_frames, merge_events, pct, rolling_hitches, stats  # noqa: F401 (реэкспорт)


def cause(fr):
    if fr["pso"]:
        return "pso"
    if not fr["cpu"] and not fr["gpu"]:
        return "unknown"  # кадры MangoHud (Linux): занятости CPU/GPU по кадру нет
    if fr["cpu"] >= 0.6 * fr["ms"]:
        return "cpu"
    if fr["gpu"] >= 0.6 * fr["ms"]:
        return "gpu"
    return "wait"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("session")
    args = ap.parse_args()
    sess = Path(args.session)
    video = sess / "video"
    frames = load_frames(video)
    if not frames:
        print("нет кадров pmcap")
        return 2

    events = []
    for group in merge_events(rolling_hitches(frames), wall=lambda h: frames[h[0]]["wall"]):
        evf = [frames[j] for j, _ in group]
        events.append({"start": evf[0]["wall"], "end": evf[-1]["wall"], "frames": evf, "median_ms": group[0][1]})

    cpu_rows = []
    cpu_path = video / "cpu-threads.csv"
    if cpu_path.exists():
        with cpu_path.open(encoding="utf-8-sig", newline="") as fh:
            for r in csv.DictReader(fh):
                cpu_rows.append((datetime.fromisoformat(r["WallTime"]), f(r["Max"]), r["MaxThread"], f(r.get("Tctl"))))
    cpu_times = [r[0] for r in cpu_rows]

    def cpu_near(t):
        if not cpu_rows:
            return None
        k = bisect.bisect_left(cpu_times, t)
        cand = [cpu_rows[x] for x in (k - 1, k) if 0 <= x < len(cpu_rows)]
        best = min(cand, key=lambda r: abs((r[0] - t).total_seconds()))
        return {"thread_max": best[1], "thread": best[2], "tctl": best[3]} if abs((best[0] - t).total_seconds()) < 1 else None

    marks = []
    marks_path = video / "marks.jsonl"
    if marks_path.exists():
        marks = [json.loads(l) for l in marks_path.read_text(encoding="utf-8-sig").splitlines() if l.strip()]

    out_events = []
    for ev in events:
        worst = max(ev["frames"], key=lambda x: x["ms"])
        kinds = Counter(cause(x) for x in ev["frames"])
        total = sum(x["ms"] for x in ev["frames"])
        e = {
            "start": ev["start"].isoformat(timespec="milliseconds"),
            "frames": len(ev["frames"]), "worst_ms": round(worst["ms"], 1), "sum_ms": round(total, 1),
            "median_ms_around": round(ev["median_ms"], 2),
            "cause": kinds.most_common(1)[0][0], "causes": dict(kinds),
            "worst_cpu_busy": round(worst["cpu"], 1), "worst_gpu_busy": round(worst["gpu"], 1),
            "load": worst["ms"] > LOAD_MS, "cpu": cpu_near(worst["wall"]),
        }
        near = []
        for n, mk in enumerate(marks, 1):
            mw = datetime.fromisoformat(mk["wall"])
            before = 30 if mk.get("source") == "f12" else 60
            if mw - timedelta(seconds=before) <= ev["start"] <= mw + timedelta(seconds=10):
                near.append(f"m{n:02d}")
        e["marks"] = near
        out_events.append(e)

    overall = stats(frames)
    play = [e for e in out_events if not e["load"]]
    summary = {
        "overall": overall,
        "events": len(out_events), "events_load": sum(1 for e in out_events if e["load"]),
        "events_play": len(play),
        "play_causes": dict(Counter(e["cause"] for e in play)),
        "play_worst_ms": sorted((e["worst_ms"] for e in play), reverse=True)[:10],
        "play_with_thread_100": sum(1 for e in play if e["cpu"] and (e["cpu"]["thread_max"] or 0) >= 95),
        "per_minute": dict(Counter(datetime.fromisoformat(e["start"]).strftime("%H:%M") for e in play)),
    }

    procs = video / "procs.json"
    if procs.exists():
        base = json.loads(procs.read_text(encoding="utf-8-sig")).get("baseline")
        if base:
            res = {}
            for key, (a, b) in base.items():
                ta, tb = datetime.fromisoformat(a), datetime.fromisoformat(b)
                res[key] = stats([x for x in frames if ta <= x["wall"] <= tb])
            summary["baseline"] = res

    (video / "hitches.json").write_text(
        json.dumps({"summary": summary, "events": out_events}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
