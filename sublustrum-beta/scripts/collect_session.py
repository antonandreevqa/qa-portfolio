# -*- coding: utf-8 -*-
"""Останавливает macmon, собирает сводку датчиков и редкактит Player.log, если он есть."""
from __future__ import print_function

import argparse
import json
import os
import platform
import signal
import sys
import time
from datetime import datetime
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

import hwmon  # noqa: E402
import redact_log  # noqa: E402

BETA = SCRIPT_DIR.parent
SESSIONS = BETA / "sessions"


def stop_watcher(session_dir):
    pid_path = session_dir / "hw.pid"
    if not pid_path.is_file():
        return False
    try:
        pid = int(pid_path.read_text(encoding="utf-8").strip())
    except ValueError:
        pid_path.unlink()
        return False
    try:
        os.killpg(pid, signal.SIGTERM)
    except OSError:
        try:
            os.kill(pid, signal.SIGTERM)
        except OSError:
            pass
    for _ in range(30):
        try:
            os.kill(pid, 0)
        except OSError:
            break
        time.sleep(0.1)
    else:
        try:
            os.killpg(pid, signal.SIGKILL)
        except OSError:
            pass
    pid_path.unlink()
    return True


def summarize_hw(session_dir):
    jsonl = session_dir / "hw.jsonl"
    meta = {}
    meta_path = session_dir / "hw_meta.json"
    if meta_path.is_file():
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except ValueError:
            meta = {}
    interval = int(meta.get("interval_ms") or 1000)
    if not jsonl.is_file():
        return {"tool": "macmon", "interval_ms": interval, "samples": 0, "metrics": [], "fans": [], "missing": ["hw.jsonl"]}
    summary = hwmon.summarize(hwmon.load_jsonl(str(jsonl)), interval)
    summary["tool"] = meta.get("tool") or "macmon"
    return summary


def player_logs(started_at):
    root = Path.home() / "Library" / "Logs"
    if not root.is_dir():
        return []
    found = []
    threshold = started_at.timestamp() - 120
    for dirpath, dirnames, filenames in os.walk(str(root)):
        dirnames[:] = [name for name in dirnames if not name.startswith(".")]
        for name in filenames:
            if name not in ("Player.log", "Player-prev.log"):
                continue
            path = Path(dirpath) / name
            try:
                if path.stat().st_mtime >= threshold:
                    found.append(path)
            except OSError:
                continue
    return found


def copy_logs(session_dir, started_at, forced):
    sources = []
    if forced:
        path = Path(forced)
        if not path.is_file():
            print("Нет файла --log " + forced)
            return 2, []
        sources = [path]
    else:
        sources = player_logs(started_at)
    raw_dir = session_dir / "logs" / "raw"
    red_dir = session_dir / "logs" / "redacted"
    raw_dir.mkdir(parents=True, exist_ok=True)
    red_dir.mkdir(parents=True, exist_ok=True)
    user = os.environ.get("USER") or ""
    computer = platform.node().split(".")[0]
    captured = []
    for index, source in enumerate(sources, 1):
        leaf = "{0:02d}_{1}".format(index, source.name)
        raw_dest = raw_dir / leaf
        red_dest = red_dir / leaf
        stats_path = str(red_dest) + ".stats.json"
        raw_dest.write_bytes(source.read_bytes())
        stats = redact_log.redact_file(str(raw_dest), str(red_dest), user, computer)
        with open(stats_path, "w", encoding="utf-8") as handle:
            json.dump(stats, handle, indent=2)
            handle.write("\n")
        captured.append({
            "file": "logs/redacted/" + leaf,
            "bytes": red_dest.stat().st_size,
            "redact_stats": stats,
        })
        print("Лог снят и отредактирован: logs/redacted/" + leaf)
    return 0, captured


def main(argv):
    parser = argparse.ArgumentParser(description="Закрыть сессию: датчики и лог")
    parser.add_argument("--session-id", default="")
    parser.add_argument("--log", default="")
    args = parser.parse_args(argv)

    session_id = args.session_id
    if not session_id:
        dirs = [path for path in SESSIONS.iterdir() if path.is_dir() and (path / "session.json").is_file()] if SESSIONS.is_dir() else []
        if not dirs:
            print("Нет ни одной сессии.")
            return 2
        session_id = sorted(path.name for path in dirs)[-1]
    session_dir = SESSIONS / session_id
    session_path = session_dir / "session.json"
    if not session_path.is_file():
        print("Нет " + str(session_path))
        return 2
    session = json.loads(session_path.read_text(encoding="utf-8"))
    started = datetime.fromisoformat(session["started_at"])

    stopped = stop_watcher(session_dir)
    time.sleep(0.2)
    summary = summarize_hw(session_dir)
    (session_dir / "hw_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print("Датчики: выборок {0}. macmon {1}.".format(summary.get("samples"), "остановлен" if stopped else "не был запущен"))

    code, captured = copy_logs(session_dir, started, args.log)
    if code != 0:
        return code
    capture = {
        "session_id": session_id,
        "ended_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "log_status": "found" if captured else "missing",
        "logs": captured,
        "hw_samples": summary.get("samples"),
    }
    (session_dir / "capture.json").write_text(
        json.dumps(capture, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    if not captured:
        print("Player.log за время сессии в ~/Library/Logs не обновлялся. Для этой игры на Mac его и не будет.")
    print("Дальше: python3 scripts/build_report.py sessions/" + session_id)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
