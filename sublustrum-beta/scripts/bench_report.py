"""Сводка замера по вариантам настроек: кадры по фазам и функции, в которых застревают кадры.

  py -3 scripts/bench_report.py sessions/<id>/bench [--etl-tool путь к etl_stacks.exe]

Вход: bench/<вариант>/phases.jsonl, pmcap-*.csv, repN.etl (если трасса снималась).
Выход: bench/report.md, bench/report.json; для трасс — repN.stacks.csv и repN.stacks.presents.csv.

1. Кадры (PresentMon) по фазам still / pan / walk, по 1 с от краёв фазы отрезается (время записи
   PresentMon известно с точностью до секунды): средний FPS, p99, 1% low, худший кадр,
   заиканий в минуту (кадр > max(25 мс, 3 x медиана фазы)), средние CPU Busy и GPU Busy.
2. Стеки (WPR): кадры берутся из событий Present в той же трассе, поэтому выборки CPU и кадры
   на одной шкале. Застрявший кадр — интервал > max(25 мс, 3 x медиана). Для потока, у которого
   в застрявших кадрах больше всего выборок (обычно главный поток Unity), считается доля выборок,
   где функция есть в стеке: в застрявших кадрах против обычных. Функции с наибольшим перевесом —
   кандидаты в причину.
"""
from __future__ import annotations

import argparse
import bisect
import csv
import json
import statistics
import subprocess
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

from frames import in_window, load_frames, phase_window, threshold, window_stats

TOOL = Path(__file__).resolve().parent.parent / "tools/etl_stacks/bin/Release/net8.0/etl_stacks.exe"


frame_stats = window_stats  # прежнее имя: bench_reps.py и старые заметки


def phases_of(vdir: Path):
    rows = [json.loads(l) for l in (vdir / "phases.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    return [r for r in rows if "phase" in r], [r for r in rows if "f10_start" in r]


def stacks_for(etl: Path, tool: Path):
    out = etl.with_suffix(".stacks.csv")
    if not out.exists():
        subprocess.run([str(tool), str(etl), str(out)], check=False)
    pres = etl.with_suffix(".stacks.presents.csv")
    if not out.exists() or not pres.exists():
        return None
    samples = []
    with out.open(encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            samples.append((datetime.fromisoformat(r["WallTime"]), r["ThreadId"], r["ThreadName"],
                            r["Stack"].split(" <- ") if r["Stack"] else []))
    with pres.open(encoding="utf-8") as fh:
        presents = sorted(datetime.fromisoformat(r["WallTime"]) for r in csv.DictReader(fh))
    return samples, presents


def analyse_stacks(samples, presents, top=30):
    if len(presents) < 100 or not samples:
        return None
    iv = [(presents[i - 1], presents[i], (presents[i] - presents[i - 1]).total_seconds() * 1000)
          for i in range(1, len(presents))]
    med = statistics.median(x[2] for x in iv)
    thr = threshold(med)
    hitch = [(a, b) for a, b, ms in iv if ms > thr]
    starts = [a for a, _ in hitch]

    def in_hitch(t):
        k = bisect.bisect_right(starts, t) - 1
        return k >= 0 and t <= hitch[k][1]

    first, last = presents[0], presents[-1]
    per_thread = Counter()
    tagged = []
    for t, tid, name, stack in samples:
        if not (first <= t <= last):
            continue
        h = in_hitch(t)
        tagged.append((h, tid, name, stack))
        if h:
            per_thread[(tid, name)] += 1
    if not per_thread:
        return {"hitch_frames": len(hitch), "median_ms": round(med, 2), "note": "в застрявших кадрах нет выборок игры"}
    (main_tid, main_name), _ = per_thread.most_common(1)[0]
    inc = {True: Counter(), False: Counter()}
    leaf = {True: Counter(), False: Counter()}
    n = {True: 0, False: 0}
    for h, tid, name, stack in tagged:
        if tid != main_tid:
            continue
        n[h] += 1
        for fn in set(stack):
            inc[h][fn] += 1
        if stack:
            top_fn = stack[0] if "!" in stack[0] else stack[0].split("+")[0]
            leaf[h][top_fn] += 1
    rows = []
    for fn, c in inc[True].most_common(400):
        sh = c / max(1, n[True])
        sn = inc[False][fn] / max(1, n[False])
        rows.append({"function": fn, "in_hitch": round(sh, 3), "normal": round(sn, 3), "excess": round(sh - sn, 3)})
    rows.sort(key=lambda r: r["excess"], reverse=True)
    return {
        "hitch_frames": len(hitch), "median_ms": round(med, 2), "threshold_ms": round(thr, 1),
        "thread": {"id": main_tid, "name": main_name, "samples_hitch": n[True], "samples_normal": n[False]},
        "threads_in_hitch": [{"id": t, "name": nm, "samples": c} for (t, nm), c in per_thread.most_common(8)],
        "top_excess": rows[:top],
        "leaf_hitch": [{"function": f, "share": round(c / max(1, n[True]), 3)} for f, c in leaf[True].most_common(15)],
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("bench")
    ap.add_argument("--etl-tool", default=str(TOOL))
    args = ap.parse_args()
    root = Path(args.bench)
    report = {}
    for vdir in sorted(p for p in root.iterdir() if p.is_dir() and (p / "phases.jsonl").exists()):
        phases, reps = phases_of(vdir)
        frames = load_frames(vdir)
        res = {"phases": {}, "stacks": {}, "warnings": [r.get("warning") for r in reps if r.get("warning")]}
        by_phase = defaultdict(lambda: ([], [], []))
        for ph in phases:
            for fr in in_window(frames, *phase_window(ph["start"], ph["end"])):
                for key in (ph["phase"], "all"):
                    by_phase[key][0].append(fr["ms"])
                    by_phase[key][1].append(fr["cpu"])
                    by_phase[key][2].append(fr["gpu"])
        for key, (ms, cpu, gpu) in by_phase.items():
            res["phases"][key] = frame_stats(ms, cpu, gpu)
        for etl in sorted(vdir.glob("rep*.etl")):
            st = stacks_for(etl, Path(args.etl_tool))
            if st:
                res["stacks"][etl.stem] = analyse_stacks(*st)
        report[vdir.name] = res

    (root / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    lines = ["# Замер по вариантам настроек", "",
             "| Вариант | FPS | p99, мс | 1% low | Худший, мс | Заиканий/мин | CPU Busy | GPU Busy |",
             "|---|---|---|---|---|---|---|---|"]
    for name, res in report.items():
        s = res["phases"].get("all")
        if s:
            lines.append(f"| {name} | {s['fps']} | {s['p99_ms']} | {s['low1_fps']} | {s['max_ms']} | "
                         f"{s['hitches_per_min']} | {s.get('cpu_busy', '')} | {s.get('gpu_busy', '')} |")
        else:
            lines.append(f"| {name} | нет кадров | | | | | | |")
    lines += ["", "По фазам (заиканий в минуту): still / pan / walk", ""]
    for name, res in report.items():
        ph = res["phases"]
        lines.append(f"- {name}: " + " / ".join(str((ph.get(k) or {}).get("hitches_per_min", "—")) for k in ("still", "pan", "walk")))
    for name, res in report.items():
        for rep, a in res["stacks"].items():
            if not a or "top_excess" not in a:
                continue
            th = a["thread"]
            lines += ["", f"## {name}, {rep}: что делает поток в застрявших кадрах", "",
                      f"Застрявших кадров {a['hitch_frames']} (порог {a['threshold_ms']} мс, медиана {a['median_ms']} мс). "
                      f"Поток {th['id']} {th['name'] or '(без имени)'}: выборок в застрявших {th['samples_hitch']}, в обычных {th['samples_normal']}.",
                      "", "| Функция | В застрявших | В обычных | Перевес |", "|---|---|---|---|"]
            for r in a["top_excess"][:20]:
                lines.append(f"| `{r['function']}` | {r['in_hitch']:.0%} | {r['normal']:.0%} | {r['excess']:+.0%} |")
    for name, res in report.items():
        for w in res["warnings"]:
            lines.append(f"\n> {name}: {w}")
    (root / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(root / "report.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
