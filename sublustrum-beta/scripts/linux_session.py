# -*- coding: utf-8 -*-
"""Сессия Sublustrum на Framework 16 (CachyOS, Proton). Аналог Start-Session + Collect-Session + Snapshot-System.

  python3 scripts/linux_session.py start --charter 01-cold-start [--language ru --preset high ...] [--no-record]
  python3 scripts/linux_session.py stop [--session-id ID]

start: папка сессии, session.json, system-start.json, датчики в hw.jsonl, запись экрана со звуком
       (gpu-screen-recorder, AV1 через VAAPI) в ~/sublustrum-video/<id>/screen.mkv и video/clock.json.
       На 09-performance экран не пишется, как и на Windows.
stop:  останавливает запись и датчики; забирает Player.log из префикса Proton (сырой + редкакнутый),
       логи MangoHud (F10) → video/pmcap-mangohud-*.csv для hitches.py и cut_marks.py,
       скриншоты Steam (F12) → shots/ и video/marks.jsonl; system-stop.json + журнал ядра за сессию.

Имя компьютера и пользователя в session.json и system-*.json не пишутся.
"""
from __future__ import print_function

import argparse
import csv
import json
import os
import platform
import re
import shutil
import signal
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))
import collect_session  # noqa: E402  stop_watcher, summarize_hw
import linux_sensors  # noqa: E402
import linux_steam as st  # noqa: E402
import redact_log  # noqa: E402

BETA = SCRIPT_DIR.parent
SESSIONS = BETA / "sessions"
VIDEO_ROOT = Path.home() / "sublustrum-video"
PREFS_SKIP = re.compile(r"^(unity|Unity)|_id_h|installation|session|consent|analytics|platform_|cloud")


def run(cmd, timeout=20):
    try:
        return subprocess.check_output(cmd, stderr=subprocess.DEVNULL, timeout=timeout).decode("utf-8", "replace")
    except (subprocess.SubprocessError, OSError):
        return ""


def now_iso():
    return datetime.now().astimezone().isoformat(timespec="milliseconds")


def write_json(path, doc):
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


# --- система
def os_name():
    pretty = ""
    for line in Path("/etc/os-release").read_text().splitlines():
        if line.startswith("PRETTY_NAME="):
            pretty = line.split("=", 1)[1].strip('"')
    return "{0}, ядро {1}".format(pretty or "Linux", platform.release())


def cpu_name():
    for line in run(["lscpu"]).splitlines():
        if line.startswith("Model name:"):
            return line.split(":", 1)[1].strip()
    return ""


def ram_gb():
    for line in Path("/proc/meminfo").read_text().splitlines():
        if line.startswith("MemTotal:"):
            return round(int(line.split()[1]) / 1024.0 / 1024.0, 1)
    return ""


def gpus():
    out = []
    name = driver = ""
    for line in run(["vulkaninfo", "--summary"]).splitlines():
        line = line.strip()
        if line.startswith("deviceName"):
            name = line.split("=", 1)[1].strip()
        elif line.startswith("driverInfo"):
            driver = line.split("=", 1)[1].strip()
            if name and "llvmpipe" not in name.lower():
                out.append("{0}; {1}".format(name, driver))
            name = driver = ""
    return out


def display():
    """Текущий режим и частота из kscreen-doctor (KDE)."""
    text = re.sub(r"\x1b\[[0-9;]*m", "", run(["kscreen-doctor", "-o"]))
    m = re.search(r"(\d+x\d+)@(\d+(?:\.\d+)?)\*", text)
    return (m.group(1), float(m.group(2))) if m else ("", None)


def audio_devices():
    try:
        sinks = json.loads(run(["pactl", "-f", "json", "list", "sinks"]) or "[]")
    except ValueError:
        return []
    return [s.get("description") or s.get("name") for s in sinks]


def power_state():
    ac = linux_sensors.read("/sys/class/power_supply/ACAD/online", int)
    dev = linux_sensors.drm_device()
    return {
        "ac_online": bool(ac) if ac is not None else None,
        "battery_percent": linux_sensors.read("/sys/class/power_supply/BAT1/capacity", int),
        "power_profile": run(["powerprofilesctl", "get"]).strip(),
        "gpu_dpm_level": linux_sensors.read(dev / "power_dpm_force_performance_level", str) if dev else "",
    }


def scheduler():
    out = run(["scxctl", "get"]).strip()
    return out or ("scx_loader неактивен" if run(["systemctl", "is-active", "scx_loader"]).strip() != "active" else "")


def game_prefs():
    """PlayerPrefs из реестра префикса (user.reg), без идентификаторов — как Snapshot-System.ps1."""
    pfx = st.prefix()
    reg = pfx / "user.reg" if pfx else None
    if not reg or not reg.is_file():
        return {}
    prefs, inside = {}, False
    for line in reg.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.startswith("["):
            inside = line.lower().startswith("[software\\\\brickworks\\\\sublustrum")
            continue
        m = re.match(r'^"(.+?)"=(.*)$', line) if inside else None
        if not m or PREFS_SKIP.search(m.group(1)):
            continue
        name, raw = re.sub(r"_h\d+$", "", m.group(1)), m.group(2)
        if raw.startswith("dword:"):
            value = int(raw[6:], 16)
        elif raw.startswith("hex"):
            data = bytes(int(x, 16) for x in re.findall(r"[0-9a-fA-F]{2}", raw.split(":", 1)[1]))
            value = data.decode("utf-8", "replace").rstrip("\x00")
        else:
            value = raw.strip('"')
        prefs[name] = value
    return prefs


def snapshot(session_dir, phase, started=None):
    res, hz = display()
    snap = {
        "phase": phase,
        "at": now_iso(),
        "game_prefs": game_prefs(),
        "power": power_state(),
        "cpu_scheduler": scheduler(),
        "gamemode_active": run(["gamemoded", "-s"]).strip(),
        "resolution": res,
        "refresh_hz": hz,
        "proton": st.compat_tool(),
        "launch_options": st.launch_options(),
        "kernel": platform.release(),
        "gpus": gpus(),
    }
    if phase == "stop" and started:
        since = started.strftime("%Y-%m-%d %H:%M:%S")
        entries = []
        for line in run(["journalctl", "--since", since, "-p", "warning", "-o", "json", "--no-pager"], timeout=60).splitlines():
            try:
                e = json.loads(line)
            except ValueError:
                continue
            if str(e.get("MESSAGE", "")).startswith("[UFW BLOCK]"):  # шум файрвола, раз в пару минут
                continue
            entries.append({
                "at": datetime.fromtimestamp(int(e.get("__REALTIME_TIMESTAMP", 0)) / 1e6).astimezone().isoformat(timespec="milliseconds"),
                "unit": e.get("_SYSTEMD_UNIT") or e.get("SYSLOG_IDENTIFIER") or "",
                "priority": e.get("PRIORITY"),
                "message": e.get("MESSAGE") if isinstance(e.get("MESSAGE"), str) else "",
            })
        text = "\n".join(e["message"] for e in entries)
        flags = []
        if re.search(r"amdgpu.*(GPU reset|ring .* timeout|GPU recovery)", text, re.I):
            flags.append("сброс GPU (amdgpu reset / ring timeout)")
        if re.search(r"amdgpu.*page fault", text, re.I):
            flags.append("page fault GPU (amdgpu)")
        if re.search(r"Out of memory|oom-kill", text, re.I):
            flags.append("OOM killer")
        dumps = run(["coredumpctl", "list", "--since", since, "--no-pager", "--no-legend"])
        if re.search(r"sublustrum|wine|proton", dumps, re.I):
            flags.append("coredump процесса игры/Wine")
        snap["journal_count"] = len(entries)
        snap["journal_units"] = sorted({e["unit"] for e in entries if e["unit"]})
        snap["journal_flags"] = flags
        raw = session_dir / "logs" / "raw"
        raw.mkdir(parents=True, exist_ok=True)
        write_json(raw / "journal.json", {"entries": entries, "coredumps": dumps.splitlines()})
    write_json(session_dir / "system-{0}.json".format(phase), snap)
    return snap


# --- start
def load_aspects():
    return json.loads((BETA / "aspects.json").read_text(encoding="utf-8"))


def start(args):
    aspects = load_aspects()
    allowed = []
    for a in aspects:
        allowed += [c for c in a.get("charters") or [] if c not in allowed]
    if args.charter not in allowed:
        print("Чартер {0} не подходит. Допустимо: {1}".format(args.charter, ", ".join(allowed)))
        return 2
    m = st.manifest()
    if not m or m.get("buildid", "0") == "0":
        print("Плейтест 4191280 не установлен (python3 scripts/linux_steam.py). Сессию не начинаю.")
        return 3
    build = args.build_id or m["buildid"]
    if args.build_id and args.build_id != m["buildid"]:
        print("Внимание: в Steam buildid {0}, а передан {1}. Steam мог обновить билд.".format(m["buildid"], args.build_id))

    session_id = datetime.now().strftime("%Y%m%d-%H%M%S")
    sd = SESSIONS / session_id
    for sub in ("shots", "logs", "video"):
        (sd / sub).mkdir(parents=True, exist_ok=True)
    res, hz = display()
    power = power_state()
    doc = {
        "session_id": session_id,
        "charter": args.charter,
        "started_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "host": "linux",
        "steam_app_playtest": st.PLAYTEST,
        "steam_app_store": st.STORE,
        "build_id": build,
        "language": args.language,
        "preset": args.preset,
        "dlss": args.dlss,
        "resolution": args.resolution or res,
        "refresh_hz": hz,
        "audio_out": args.audio_out,
        "audio_devices": audio_devices(),
        "os": os_name(),
        "cpu": cpu_name(),
        "ram_gb": ram_gb(),
        "gpus": gpus(),
        "proton": st.compat_tool(),
        "monitor": "linux_sensors + MangoHud",
        "fps_note": "",
        "hitch_note": "",
        "notes": args.notes,
        "coverage": [{"aspect": a["id"], "title": a.get("title") or a["id"],
                      "state": "in-session" if args.charter in (a.get("charters") or []) else "not-run"} for a in aspects],
    }
    write_json(sd / "session.json", doc)
    (sd / "bugs.json").write_text("[]\n", encoding="utf-8")
    snapshot(sd, "start")

    log = open(str(sd / "hw.err"), "w")
    proc = subprocess.Popen([sys.executable, str(SCRIPT_DIR / "linux_sensors.py"), "--out", str(sd / "hw.jsonl"),
                             "--interval-ms", str(args.interval_ms)], stdout=log, stderr=log, start_new_session=True)
    log.close()
    (sd / "hw.pid").write_text(str(proc.pid) + "\n", encoding="utf-8")
    write_json(sd / "hw_meta.json", {"pid": proc.pid, "interval_ms": args.interval_ms, "tool": "linux_sensors"})

    print("Сессия: " + session_id)
    print("Чартер: " + str(BETA / "charters" / (args.charter + ".md")))
    print("buildid {0}, Proton {1}, экран {2} @ {3} Гц".format(build, doc["proton"] or "?", doc["resolution"], hz))
    if not power["ac_online"]:
        print("ВНИМАНИЕ: ноутбук на батарее. Для замеров подключи зарядку — на батарее APU режет мощность.")
    if power["power_profile"] != "performance":
        print("ВНИМАНИЕ: профиль питания «{0}». Для замеров: powerprofilesctl set performance".format(power["power_profile"]))

    record = not args.no_record and args.charter != "09-performance"
    if record:
        if not shutil.which("gpu-screen-recorder"):
            print("gpu-screen-recorder не найден — экран не пишется.")
        else:
            out_dir = VIDEO_ROOT / session_id
            out_dir.mkdir(parents=True, exist_ok=True)
            video = out_dir / "screen.mkv"
            log = open(str(out_dir / "gsr.log"), "w")
            rec = subprocess.Popen(["gpu-screen-recorder", "-w", "screen", "-f", str(args.fps), "-k", "av1",
                                    "-q", "very_high", "-a", "default_output", "-c", "mkv", "-o", str(video)],
                                   stdout=log, stderr=log, start_new_session=True)
            log.close()
            zero = now_iso()
            time.sleep(2.0)
            if rec.poll() is not None:
                print("Запись экрана не стартовала, см. " + str(out_dir / "gsr.log"))
            else:
                (sd / "rec.pid").write_text(str(rec.pid) + "\n", encoding="utf-8")
                write_json(sd / "video" / "clock.json", {"video": str(video), "started_at": zero, "recorder": "gpu-screen-recorder"})
                print("Экран и звук пишутся в " + str(video))
    print("")
    print("Дальше: запусти плейтест в Steam. В игре F10 — начать/остановить лог кадров MangoHud, F12 — скриншот-отметка бага.")
    print("Shift_R+F11 — спрятать/показать оверлей. После игры, выйдя в меню:")
    print("  python3 scripts/linux_session.py stop")
    return 0


# --- stop
def stop_recorder(sd):
    pid_path = sd / "rec.pid"
    if not pid_path.is_file():
        return False
    pid = int(pid_path.read_text().strip())
    try:
        os.kill(pid, signal.SIGINT)  # SIGINT — gsr дописывает контейнер
    except OSError:
        pid_path.unlink()
        return False
    for _ in range(150):
        try:
            os.kill(pid, 0)
        except OSError:
            break
        time.sleep(0.1)
    pid_path.unlink()
    return True


def player_logs(started):
    pfx = st.prefix()
    if not pfx:
        return []
    low = pfx / "drive_c" / "users" / "steamuser" / "AppData" / "LocalLow"
    limit = started.timestamp() - 120
    return sorted(p for p in low.rglob("Player*.log")
                  if p.name in ("Player.log", "Player-prev.log") and p.stat().st_mtime >= limit)


def copy_logs(sd, started):
    raw, red = sd / "logs" / "raw", sd / "logs" / "redacted"
    raw.mkdir(parents=True, exist_ok=True)
    red.mkdir(parents=True, exist_ok=True)
    sources = player_logs(started)
    proton_log = Path(os.environ.get("PROTON_LOG_DIR", str(Path.home()))) / "steam-{0}.log".format(st.PLAYTEST)
    if proton_log.is_file() and proton_log.stat().st_mtime >= started.timestamp():
        sources.append(proton_log)
    user, computer = os.environ.get("USER", ""), platform.node().split(".")[0]
    captured = []
    for i, src in enumerate(sources, 1):
        leaf = "{0:02d}_{1}".format(i, src.name)
        shutil.copy2(str(src), str(raw / leaf))
        stats = redact_log.redact_file(str(raw / leaf), str(red / leaf), user, computer)
        write_json(red / (leaf + ".stats.json"), stats)
        captured.append({"file": "logs/redacted/" + leaf, "bytes": (red / leaf).stat().st_size,
                         "source_mtime": datetime.fromtimestamp(src.stat().st_mtime).astimezone().isoformat(timespec="seconds"),
                         "redact_stats": stats})
        print("Лог: logs/redacted/" + leaf)
    return captured


MANGO_NAME = re.compile(r"(\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2})")


def convert_mangohud(src, video_dir):
    """Лог MangoHud → pmcap-mangohud-ГГММДД-ЧЧММСС.csv с колонками PresentMon, которые читают hitches/cut_marks.

    MsCPUBusy/MsGPUBusy у MangoHud нет — hitches.py помечает такие заикания причиной unknown.
    """
    m = MANGO_NAME.search(src.name)
    start = datetime.strptime(m.group(1), "%Y-%m-%d_%H-%M-%S") if m else datetime.fromtimestamp(src.stat().st_ctime)
    lines = src.read_text(encoding="utf-8", errors="replace").splitlines()
    head_i = next((i for i, l in enumerate(lines) if l.startswith("fps,") or ",frametime," in l), None)
    if head_i is None:
        return None
    rows = list(csv.DictReader(lines[head_i:]))
    if not rows:
        return None
    elapsed = [float(r.get("elapsed") or 0) for r in rows]
    scale = 1e9 if max(elapsed) > 1e7 else 1.0  # MangoHud пишет наносекунды
    out = video_dir / "pmcap-mangohud-{0}.csv".format(start.strftime("%y%m%d-%H%M%S"))
    extra = [c for c in ("cpu_load", "gpu_load", "cpu_temp", "gpu_temp", "gpu_core_clock", "gpu_power", "cpu_power",
                         "gpu_vram_used", "ram_used", "swap_used", "process_rss") if c in rows[0]]
    with out.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["TimeInSeconds", "MsBetweenPresents", "FPS"] + extra)
        for r, e in zip(rows, elapsed):
            w.writerow(["{0:.6f}".format(e / scale), r.get("frametime", ""), r.get("fps", "")] + [r.get(c, "") for c in extra])
    return out, len(rows)


def collect_mangohud(sd, started):
    src_dir = VIDEO_ROOT / "mangohud"
    done = []
    if not src_dir.is_dir():
        return done
    for src in sorted(src_dir.glob("*.csv")):
        if src.stat().st_mtime < started.timestamp() or src.name.endswith("_summary.csv"):
            continue
        shutil.copy2(str(src), str(sd / "video" / ("mangohud-" + src.name)))
        res = convert_mangohud(src, sd / "video")
        if res:
            done.append({"source": "video/mangohud-" + src.name, "pmcap": "video/" + res[0].name, "frames": res[1]})
            print("Кадры MangoHud: {0} → {1} ({2} кадров)".format(src.name, res[0].name, res[1]))
    return done


SHOT_NAME = re.compile(r"^(\d{14})_\d+\.(jpg|png)$")


def collect_shots(sd, started):
    folder = st.screenshots_dir()
    if not folder or not folder.is_dir():
        return 0
    marks_path = sd / "video" / "marks.jsonl"
    known = set()
    if marks_path.is_file():
        known = {json.loads(l).get("shot") for l in marks_path.read_text(encoding="utf-8").splitlines() if l.strip()}
    n = 0
    with marks_path.open("a", encoding="utf-8") as marks:
        for src in sorted(folder.iterdir()):
            m = SHOT_NAME.match(src.name)
            if not m:
                continue
            wall = datetime.strptime(m.group(1), "%Y%m%d%H%M%S").astimezone()
            if wall < started - timedelta(seconds=5):
                continue
            leaf = "f12-{0}.{1}".format(wall.strftime("%H%M%S"), m.group(2))
            if (sd / "shots" / leaf).exists():
                leaf = "f12-{0}-{1}".format(wall.strftime("%H%M%S"), src.name)
            rel = "shots/" + leaf
            if rel in known:
                continue
            shutil.copy2(str(src), str(sd / "shots" / leaf))
            marks.write(json.dumps({"source": "f12", "wall": wall.isoformat(timespec="seconds"), "text": "", "shot": rel},
                                   ensure_ascii=False) + "\n")
            n += 1
    return n


def stop(args):
    if args.session_id:
        sd = SESSIONS / args.session_id
    else:
        dirs = sorted(p for p in SESSIONS.glob("*") if (p / "session.json").is_file()) if SESSIONS.is_dir() else []
        if not dirs:
            print("Нет ни одной сессии.")
            return 2
        sd = dirs[-1]
    session = json.loads((sd / "session.json").read_text(encoding="utf-8"))
    started = datetime.fromisoformat(session["started_at"])

    if stop_recorder(sd):
        print("Запись экрана остановлена.")
    stopped = collect_session.stop_watcher(sd)
    time.sleep(0.2)
    summary = collect_session.summarize_hw(sd)
    write_json(sd / "hw_summary.json", summary)
    print("Датчики: выборок {0}{1}.".format(summary.get("samples"), "" if stopped else " (сборщик уже не работал)"))

    captured = copy_logs(sd, started)
    frames = collect_mangohud(sd, started)
    shots = collect_shots(sd, started)
    snap = snapshot(sd, "stop", started)
    write_json(sd / "capture.json", {
        "session_id": sd.name,
        "ended_at": now_iso(),
        "log_status": "found" if captured else "missing",
        "logs": captured,
        "mangohud": frames,
        "f12_shots": shots,
        "hw_samples": summary.get("samples"),
    })
    print("Скриншотов F12: {0}. Журнал: {1} предупреждений, флаги: {2}".format(
        shots, snap.get("journal_count"), "; ".join(snap.get("journal_flags") or []) or "нет"))
    if not captured:
        print("Player.log в префиксе за время сессии не обновлялся.")
    if not frames:
        print("Логов MangoHud нет — F10 в игре не нажимали или оверлей не подключён (linux_setup.py).")
    rel = "sessions/" + sd.name
    print("\nДальше:")
    if frames:
        print("  python3 scripts/hitches.py " + rel)
    if shots:
        print("  python3 scripts/cut_marks.py " + rel)
    print("  python3 scripts/build_report.py " + rel)
    print("Сырые логи и ролик не коммитить и не кидать в чат: в чат только logs/redacted.")
    return 0


def main(argv):
    ap = argparse.ArgumentParser(description="Сессия Sublustrum на Linux")
    sub = ap.add_subparsers(dest="cmd")
    a = sub.add_parser("start")
    a.add_argument("--charter", required=True)
    a.add_argument("--language", default="")
    a.add_argument("--preset", default="")
    a.add_argument("--dlss", default="off")
    a.add_argument("--resolution", default="")
    a.add_argument("--audio-out", default="")
    a.add_argument("--build-id", default="")
    a.add_argument("--notes", default="")
    a.add_argument("--interval-ms", type=int, default=1000)
    a.add_argument("--fps", type=int, default=60)
    a.add_argument("--no-record", action="store_true")
    b = sub.add_parser("stop")
    b.add_argument("--session-id", default="")
    args = ap.parse_args(argv)
    if args.cmd == "start":
        return start(args)
    if args.cmd == "stop":
        return stop(args)
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
