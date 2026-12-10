"""Кадры и заикания: одно определение для всех скриптов пака.

Заикание — кадр длиннее threshold(медиана) = max(25 мс, 3 × медиана). Медиана берётся двумя способами,
и это единственная разница между ними:

  rolling — по соседним кадрам (окно 240 кадров и по 240 с каждой стороны). Для сессии: сцены и нагрузка
            меняются, одна медиана на час игры занизила бы порог в лёгких местах и завысила в тяжёлых.
            hitches.py, audio_hitch.py.
  window  — одна медиана на окно (фаза замера: still / pan / walk). Условия в фазе постоянны, а чужие
            кадры соседней фазы порог не сдвигают. bench_report.py, bench_reps.py, linux_smoke.py.

Подряд идущие заикания ближе MERGE_S — одно событие (rolling). В окне считаются кадры, не события:
hitches_per_min = кадров-заиканий / длительность окна по сумме кадров (так посчитаны цифры SL-001).
С краёв фазы отрезается EDGE_S: время записи PresentMon и MangoHud известно до секунды (имя файла).
Событие с кадром длиннее LOAD_MS — загрузка, а не заикание.

Кадр — dict: wall (datetime с зоной), ms, cpu, gpu (0, если источник не даёт — MangoHud), pso, anim.
"""
from __future__ import annotations

import csv
import re
import statistics
from datetime import datetime, timedelta
from pathlib import Path

HITCH_MIN_MS = 25.0
HITCH_K = 3.0
ROLL_WIN = 240
MERGE_S = 1.0
EDGE_S = 1.0
LOAD_MS = 500.0

PMCAP_RE = re.compile(r"^pmcap-.+-(\d{6})-(\d{6})\.csv$")


def f(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def threshold(median_ms: float) -> float:
    return max(HITCH_MIN_MS, HITCH_K * median_ms)


def load_frames(video: Path):
    """Все pmcap-*.csv папки (PresentMon или MangoHud, приведённый linux_session.convert_mangohud), по времени стены."""
    frames = []
    for path in sorted(Path(video).glob("pmcap-*.csv")):
        m = PMCAP_RE.match(path.name)
        if not m:
            continue
        start = datetime.strptime(m.group(1) + m.group(2), "%y%m%d%H%M%S").astimezone()
        with path.open(encoding="utf-8-sig", newline="") as fh:
            for r in csv.DictReader(fh):
                t = f(r.get("TimeInSeconds"))
                ft = f(r.get("MsBetweenPresents"))
                if t is None or ft is None:
                    continue
                frames.append({
                    "wall": start + timedelta(seconds=t), "ms": ft,
                    "cpu": f(r.get("MsCPUBusy")) or 0.0, "gpu": f(r.get("MsGPUBusy")) or 0.0,
                    "pso": (f(r.get("PSOCompileCount")) or 0) > 0 or (f(r.get("MsPSOCompileTime")) or 0) > 0,
                    "anim": f(r.get("MsAnimationError")),
                })
    frames.sort(key=lambda x: x["wall"])
    return frames


def pct(values, p):
    s = sorted(values)
    return s[min(len(s) - 1, int(len(s) * p))] if s else None


def stats(frames):
    """Сводка без порога заиканий: FPS, перцентили, счёт кадров длиннее 25/50/100 мс (hitches.py)."""
    ms = [x["ms"] for x in frames]
    if not ms:
        return {}
    return {
        "frames": len(ms), "avg_ms": round(statistics.fmean(ms), 2), "median_ms": round(statistics.median(ms), 2),
        "p99_ms": round(pct(ms, 0.99), 2), "p999_ms": round(pct(ms, 0.999), 2), "max_ms": round(max(ms), 1),
        "avg_fps": round(1000 / statistics.fmean(ms), 1),
        "low1_fps": round(1000 / statistics.fmean(sorted(ms)[-max(1, len(ms) // 100):]), 1),
        "cpu_busy_avg": round(statistics.fmean(x["cpu"] for x in frames), 2),
        "gpu_busy_avg": round(statistics.fmean(x["gpu"] for x in frames), 2),
        "over_25ms": sum(1 for v in ms if v > 25), "over_50ms": sum(1 for v in ms if v > 50),
        "over_100ms": sum(1 for v in ms if v > 100),
    }


def rolling_hitches(frames, win: int = ROLL_WIN):
    """[(индекс кадра, медиана окна)] — заикания по скользящей медиане."""
    ms = [x["ms"] for x in frames]
    out = []
    for i in range(0, len(frames), win):
        med = statistics.median(ms[max(0, i - win): i + 2 * win])
        thr = threshold(med)
        for j in range(i, min(i + win, len(frames))):
            if frames[j]["ms"] > thr:
                out.append((j, med))
    return out


def merge_events(items, wall=lambda x: x["wall"], gap: float = MERGE_S):
    """Группы подряд идущих элементов, у которых соседние ближе gap секунд."""
    groups = []
    for it in items:
        if groups and (wall(it) - wall(groups[-1][-1])).total_seconds() < gap:
            groups[-1].append(it)
        else:
            groups.append([it])
    return groups


def phase_window(start: str, end: str, edge: float = EDGE_S):
    """Границы фазы из phases.jsonl без краёв."""
    return (datetime.fromisoformat(start) + timedelta(seconds=edge),
            datetime.fromisoformat(end) - timedelta(seconds=edge))


def in_window(frames, a, b):
    return [x for x in frames if a <= x["wall"] <= b]


def window_stats(ms, cpu=None, gpu=None):
    """Сводка окна (фазы) с порогом по медиане окна. None, если кадров меньше 10."""
    if len(ms) < 10:
        return None
    thr = threshold(statistics.median(ms))
    dur_min = sum(ms) / 60000
    worst = sorted(ms)[-max(1, len(ms) // 100):]
    s = {
        "frames": len(ms), "fps": round(1000 / statistics.fmean(ms), 1),
        "p99_ms": round(sorted(ms)[int(len(ms) * 0.99)], 2), "low1_fps": round(1000 / statistics.fmean(worst), 1),
        "max_ms": round(max(ms), 1), "hitches_per_min": round(sum(1 for v in ms if v > thr) / dur_min, 2),
    }
    if cpu:
        s["cpu_busy"] = round(statistics.fmean(cpu), 2)
    if gpu:
        s["gpu_busy"] = round(statistics.fmean(gpu), 2)
    return s
