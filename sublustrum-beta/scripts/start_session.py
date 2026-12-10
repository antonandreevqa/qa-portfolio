# -*- coding: utf-8 -*-
"""Сессия на этом Mac: session.json и фоновый macmon pipe в hw.jsonl.

Имя компьютера, серийный номер и UUID в файл не пишутся.
Игру не запускает. На этом Mac билда Sublustrum нет.
"""
from __future__ import print_function

import argparse
import json
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
BETA = SCRIPT_DIR.parent
SESSIONS = BETA / "sessions"


def load_aspects():
    with (BETA / "aspects.json").open(encoding="utf-8") as handle:
        return json.load(handle)


def valid_charters(aspects):
    found = []
    for aspect in aspects:
        for charter in aspect.get("charters") or []:
            if charter not in found:
                found.append(charter)
    return found


def display_resolutions():
    try:
        out = subprocess.check_output(
            ["system_profiler", "SPDisplaysDataType"],
            stderr=subprocess.DEVNULL,
            timeout=40,
        )
    except (subprocess.SubprocessError, OSError):
        return []
    text = out.decode("utf-8", "replace")
    resolutions = []
    for line in text.splitlines():
        if "Resolution:" in line:
            resolutions.append(line.split(":", 1)[1].strip())
    return resolutions


def audio_names():
    try:
        out = subprocess.check_output(
            ["system_profiler", "SPAudioDataType", "-json"],
            stderr=subprocess.DEVNULL,
            timeout=40,
        )
    except (subprocess.SubprocessError, OSError):
        return []
    try:
        data = json.loads(out.decode("utf-8", "replace"))
    except ValueError:
        return []
    names = []

    def walk(node):
        if isinstance(node, dict):
            name = node.get("_name")
            if isinstance(name, str) and name and name not in names:
                names.append(name)
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(data)
    return names


def os_version():
    try:
        out = subprocess.check_output(["sw_vers", "-productVersion"], stderr=subprocess.DEVNULL, timeout=10)
        return "macOS " + out.decode("utf-8", "replace").strip()
    except (subprocess.SubprocessError, OSError):
        return "macOS"


def soc_snapshot():
    if not shutil.which("macmon"):
        return None
    try:
        out = subprocess.check_output(
            ["macmon", "pipe", "-s", "1", "--soc-info", "-i", "1000"],
            stderr=subprocess.DEVNULL,
            timeout=20,
        )
    except (subprocess.SubprocessError, OSError):
        return None
    for line in out.decode("utf-8", "replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            return json.loads(line)
        except ValueError:
            continue
    return None


def start_watcher(session_dir, interval_ms):
    out_path = session_dir / "hw.jsonl"
    err_path = session_dir / "hw.err"
    stdout = open(str(out_path), "w")
    stderr = open(str(err_path), "w")
    proc = subprocess.Popen(
        ["macmon", "pipe", "-i", str(interval_ms)],
        stdout=stdout,
        stderr=stderr,
        start_new_session=True,
    )
    stdout.close()
    stderr.close()
    (session_dir / "hw.pid").write_text(str(proc.pid) + "\n", encoding="utf-8")
    (session_dir / "hw_meta.json").write_text(
        json.dumps({"pid": proc.pid, "interval_ms": interval_ms, "tool": "macmon"}, indent=2) + "\n",
        encoding="utf-8",
    )
    return proc.pid


def main(argv):
    parser = argparse.ArgumentParser(description="Начать сессию Sublustrum на этом Mac")
    parser.add_argument("--charter", required=True)
    parser.add_argument("--language", default="")
    parser.add_argument("--preset", default="")
    parser.add_argument("--dlss", default="")
    parser.add_argument("--resolution", default="")
    parser.add_argument("--audio-out", default="")
    parser.add_argument("--build-id", default="")
    parser.add_argument("--notes", default="")
    parser.add_argument("--interval-ms", type=int, default=1000)
    args = parser.parse_args(argv)

    if args.charter == "00-regressions":
        print("00-regressions — список регрессий, не сессия.")
        return 2
    aspects = load_aspects()
    allowed = valid_charters(aspects)
    if args.charter not in allowed:
        print("Неизвестный чартер. Допустимо: " + ", ".join(allowed))
        return 2
    charter_file = BETA / "charters" / (args.charter + ".md")
    if not charter_file.is_file():
        print("Нет файла " + str(charter_file))
        return 2

    sample = soc_snapshot()
    soc = (sample or {}).get("soc") if isinstance(sample, dict) else None
    if not isinstance(soc, dict):
        soc = {}
    resolutions = display_resolutions()
    resolution = args.resolution or (resolutions[0] if resolutions else "")
    chip = soc.get("chip_name") or ""
    p_cores = soc.get("pcpu_cores")
    e_cores = soc.get("ecpu_cores")
    gpu_cores = soc.get("gpu_cores")
    cpu_label = chip
    if p_cores or e_cores:
        cpu_label = "{0}, {1}P+{2}E".format(chip or "Apple Silicon", p_cores or 0, e_cores or 0)
    gpus = []
    if chip or gpu_cores:
        gpus.append("{0}, ядер GPU: {1}".format(chip or "GPU", gpu_cores if gpu_cores is not None else "не сказано"))

    session_id = datetime.now().strftime("%Y%m%d-%H%M%S")
    session_dir = SESSIONS / session_id
    if session_dir.exists():
        session_id = session_id + "-2"
        session_dir = SESSIONS / session_id
    (session_dir / "shots").mkdir(parents=True)
    (session_dir / "logs").mkdir()

    coverage = []
    for aspect in aspects:
        state = "in-session" if args.charter in (aspect.get("charters") or []) else "not-run"
        coverage.append({"aspect": aspect["id"], "title": aspect.get("title") or aspect["id"], "state": state})

    ram_gb = soc.get("memory_gb")
    doc = {
        "session_id": session_id,
        "charter": args.charter,
        "started_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "host": "mac",
        "steam_app_playtest": "4191280",
        "steam_app_store": "4151300",
        "build_id": args.build_id,
        "language": args.language,
        "preset": args.preset,
        "dlss": args.dlss,
        "resolution": resolution,
        "audio_out": args.audio_out,
        "audio_devices": audio_names(),
        "os": os_version(),
        "cpu": cpu_label,
        "ram_gb": ram_gb if ram_gb is not None else "",
        "gpus": gpus,
        "model_id": soc.get("mac_model") or "",
        "monitor": "macmon" if shutil.which("macmon") else "",
        "fps_note": "",
        "hitch_note": "",
        "notes": args.notes,
        "coverage": coverage,
    }
    (session_dir / "session.json").write_text(
        json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (session_dir / "bugs.json").write_text("[]\n", encoding="utf-8")

    print("Сессия: " + session_id)
    print("Папка: " + str(session_dir))
    print("Чартер: " + str(charter_file))
    if not shutil.which("macmon"):
        print("macmon не найден. Сессия создана, датчики не пишутся. Поставь: brew install macmon")
        return 0
    pid = start_watcher(session_dir, args.interval_ms)
    print("macmon пишет hw.jsonl, pid " + str(pid) + ", интервал " + str(args.interval_ms) + " мс.")
    print("Серийный номер и имя компьютера в session.json не пишутся.")
    print("Билда Sublustrum на этом Mac нет. Датчики — этого ноутбука, не кадров игры.")
    print("После сессии:")
    print("  python3 scripts/collect_session.py --session-id " + session_id)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
