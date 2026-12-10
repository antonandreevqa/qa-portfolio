"""Клипы и срезы PresentMon по отметкам сессии.

Вход в sessions/<id>/video/:
  marks.jsonl  — строки {"source": "f12"|"chat", "wall": ISO-время, "text": "..."}
  clock.json   — {"video": путь к ролику, "started_at": ISO-время нуля ролика}; на 09-performance его нет
  pmcap-*.csv  — копии записей PresentMon (без -stats)
  clock.json "audio" + audio.json — системный звук audio_loopback.py (s16le)
  cpu-threads.csv — лог cpu_overlay.py (загрузка 64 потоков, Tctl и максимум CCD)
  ../saves/index.jsonl — снимки сохранений save_watch.py: в index.json поле save — последний снимок до отметки

Выход в sessions/<id>/video/clips/:
  mNN.mkv         — кусок ролика и звука без перекодирования: картинка копией с ближайшего ключевого кадра
                    до начала окна, звук PCM; синхрон — общим сдвигом дорожек (если ролика нет — mNN.wav)
  mNN.pmcap.csv   — кадры PresentMon за те же секунды стены
  mNN.cpu.csv     — загрузка потоков CPU за те же секунды
  index.json      — окно каждой отметки и сводка кадров

Окно: f12 — 30 с до и 10 с после, chat — 60 с до и 0 после.
Время начала записи PresentMon берётся из имени файла (точность — секунда),
время кадра — начало записи + TimeInSeconds.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

WINDOWS = {"f12": (30.0, 10.0), "chat": (60.0, 0.0)}
PMCAP_RE = re.compile(r"^pmcap-.+-(\d{6})-(\d{6})\.csv$")


def parse_wall(value: str) -> datetime:
    dt = datetime.fromisoformat(value)
    return dt.astimezone()  # без зоны — местное время


def pmcap_start(path: Path) -> datetime | None:
    m = PMCAP_RE.match(path.name)
    if not m:
        return None
    return datetime.strptime(m.group(1) + m.group(2), "%y%m%d%H%M%S").astimezone()


def num(value: str) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def slice_pmcap(files, t_from: datetime, t_to: datetime, out: Path):
    header = None
    rows = []
    for path, start in files:
        with path.open(encoding="utf-8-sig", newline="") as fh:
            reader = csv.reader(fh)
            head = next(reader, None)
            if not head or "TimeInSeconds" not in head:
                continue
            idx = head.index("TimeInSeconds")
            for row in reader:
                t = num(row[idx]) if idx < len(row) else None
                if t is None:
                    continue
                wall = start + timedelta(seconds=t)
                if t_from <= wall <= t_to:
                    if header is None:
                        header = ["WallTime"] + head
                    rows.append([wall.isoformat(timespec="milliseconds")] + row)
    if not rows:
        return None
    with out.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(rows)
    col = {name: i for i, name in enumerate(header)}

    def series(name):
        i = col.get(name)
        return [v for v in (num(r[i]) for r in rows) if v is not None] if i is not None else []

    frame = series("MsBetweenPresents")
    gpu_temp = series("GPUTemperature")
    gpu_power = series("GPUPower")
    return {
        "frames": len(rows),
        "frame_ms_max": max(frame) if frame else None,
        "frames_over_33ms": sum(1 for v in frame if v > 33.3),
        "gpu_temp_max": max(gpu_temp) if gpu_temp else None,
        "gpu_power_max": max(gpu_power) if gpu_power else None,
    }


def slice_cpu(path: Path, t_from: datetime, t_to: datetime, out: Path):
    """Срез лога cpu_overlay.py (первый столбец WallTime) за окно отметки."""
    with path.open(encoding="utf-8-sig", newline="") as fh:
        reader = csv.reader(fh)
        head = next(reader, None)
        if not head or head[0] != "WallTime":
            return None
        rows = [r for r in reader if r and t_from <= parse_wall(r[0]) <= t_to]
    if not rows:
        return None
    with out.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(head)
        w.writerows(rows)
    col = {name: i for i, name in enumerate(head)}
    mx = [num(r[col["Max"]]) or 0.0 for r in rows]
    peak = mx.index(max(mx))
    def series(name):
        return [v for v in (num(r[col[name]]) for r in rows) if v is not None] if name in col else []

    temps, ccd = series("Tctl"), series("CcdMax")
    return {
        "samples": len(rows),
        "thread_max": max(mx),
        "thread_max_id": int(rows[peak][col["MaxThread"]]),
        "threads_over90_max": max(int(num(r[col["Over90"]]) or 0) for r in rows),
        "cpu_avg_max": max(num(r[col["Avg"]]) or 0.0 for r in rows),
        "cpu_tctl_max": max(temps) if temps else None,
        "cpu_ccd_max": max(ccd) if ccd else None,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("session", help="папка sessions/<id>")
    ap.add_argument("--ffmpeg", default="ffmpeg")
    ap.add_argument("--dry-run", action="store_true", help="только посчитать окна")
    args = ap.parse_args()

    video_dir = Path(args.session) / "video"
    marks_path = video_dir / "marks.jsonl"
    if not marks_path.exists():
        print(f"нет {marks_path}", file=sys.stderr)
        return 2
    marks = [json.loads(line) for line in marks_path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]

    clock = None
    clock_path = video_dir / "clock.json"
    if clock_path.exists():
        clock = json.loads(clock_path.read_text(encoding="utf-8-sig"))
    video = Path(clock["video"]) if clock and clock.get("video") else None
    zero = parse_wall(clock["started_at"]) if clock and clock.get("started_at") else None

    # звук: clock.json -> "audio": путь к audio.pcm, рядом audio.json (rate, channels, started_at)
    audio = audio_meta = None
    audio_path = Path(clock["audio"]) if clock and clock.get("audio") else video_dir / "audio.pcm"
    if audio_path.exists() and audio_path.with_name("audio.json").exists():
        audio = audio_path
        audio_meta = json.loads(audio_path.with_name("audio.json").read_text(encoding="utf-8-sig"))
        audio_zero = parse_wall(audio_meta["started_at"])

    pmcaps = sorted(
        (p, s) for p in video_dir.glob("pmcap-*.csv")
        if not p.name.endswith("-stats.csv") and (s := pmcap_start(p)) is not None
    )

    cpu_log = video_dir / "cpu-threads.csv"
    saves = []
    saves_index = video_dir.parent / "saves" / "index.jsonl"
    if saves_index.exists():
        saves = [json.loads(l) for l in saves_index.read_text(encoding="utf-8-sig").splitlines() if l.strip()]
    clips = video_dir / "clips"
    clips.mkdir(exist_ok=True)
    index = []
    for n, mark in enumerate(marks, 1):
        name = f"m{n:02d}"
        before, after = WINDOWS.get(mark.get("source", "chat"), WINDOWS["chat"])
        wall = parse_wall(mark["wall"])
        t_from, t_to = wall - timedelta(seconds=before), wall + timedelta(seconds=after)
        entry = {"clip": name, "source": mark.get("source"), "wall": mark["wall"], "text": mark.get("text", ""),
                 "from": t_from.isoformat(timespec="seconds"), "to": t_to.isoformat(timespec="seconds")}
        if zero is not None:
            v_from = max(0.0, (t_from - zero).total_seconds())
            v_to = (t_to - zero).total_seconds()
            entry["video_from_s"], entry["video_to_s"] = round(v_from, 2), round(v_to, 2)
            if v_to > 0 and video and video.exists() and not args.dry_run:
                # без перекодирования. Поиск копией начинается с ключевого кадра до v_from, ffmpeg сдвигает
                # все дорожки на одну величину, поэтому звук, отрезанный с v_from, совпадает с картинкой;
                # в первые доли секунды до v_from клип идёт без звука
                out = clips / f"{name}.mkv"
                cmd = [args.ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
                       "-ss", f"{v_from:.3f}", "-i", str(video)]
                a_from = (zero + timedelta(seconds=v_from) - audio_zero).total_seconds() if audio else -1
                if audio and a_from >= 0:
                    cmd += ["-ss", f"{a_from:.3f}",
                            "-f", "s16le", "-ar", str(audio_meta["rate"]), "-ac", str(audio_meta["channels"]),
                            "-i", str(audio), "-map", "0:v", "-map", "1:a", "-c:a", "copy"]
                    entry["audio"] = True
                cmd += ["-t", f"{v_to - v_from:.3f}", "-c:v", "copy", str(out)]
                res = subprocess.run(cmd)
                entry["video"] = f"video/clips/{name}.mkv" if res.returncode == 0 else f"ffmpeg код {res.returncode}"
        if audio and not entry.get("video") and not args.dry_run:
            a_from = max(0.0, (t_from - audio_zero).total_seconds())
            a_to = (t_to - audio_zero).total_seconds()
            if a_to > 0:
                out = clips / f"{name}.wav"
                cmd = [args.ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{a_from:.3f}",
                       "-t", f"{a_to - a_from:.3f}", "-f", "s16le", "-ar", str(audio_meta["rate"]),
                       "-ac", str(audio_meta["channels"]), "-i", str(audio), "-c:a", "copy", str(out)]
                res = subprocess.run(cmd)
                entry["audio_clip"] = f"video/clips/{name}.wav" if res.returncode == 0 else f"ffmpeg код {res.returncode}"
        if pmcaps and not args.dry_run:
            summary = slice_pmcap(pmcaps, t_from, t_to, clips / f"{name}.pmcap.csv")
            if summary:
                entry["pmcap"] = f"video/clips/{name}.pmcap.csv"
                entry["pmcap_summary"] = summary
        if cpu_log.exists() and not args.dry_run:
            summary = slice_cpu(cpu_log, t_from, t_to, clips / f"{name}.cpu.csv")
            if summary:
                entry["cpu"] = f"video/clips/{name}.cpu.csv"
                entry["cpu_summary"] = summary
        before_mark = [sv for sv in saves if parse_wall(sv["wall"]) <= wall]
        if before_mark:
            entry["save"] = f"saves/{before_mark[-1]['dir']}"
        index.append(entry)
        print(f"{name} {entry.get('source')} {entry['from']} .. {entry['to']} "
              f"video={entry.get('video', '—')} pmcap={entry.get('pmcap_summary', {}).get('frames', 0)}")

    (clips / "index.json").write_text(json.dumps(index, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
