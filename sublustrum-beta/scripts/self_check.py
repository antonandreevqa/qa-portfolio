# -*- coding: utf-8 -*-
"""Проверка редакции и отчёта без игры и без сети. Запуск: py -3 scripts\\self_check.py"""
from __future__ import print_function

import json
import shutil
import sys
import tempfile
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
BETA = SCRIPT_DIR.parent
sys.path.insert(0, str(SCRIPT_DIR))

import build_report  # noqa: E402
import hwmon  # noqa: E402
import redact_log  # noqa: E402


def fail(message):
    print("FAIL " + message)
    return 1


def main():
    sample = (
        r"C:\Users\Anton\AppData\LocalLow\Brickworks\Sublustrum\Player.log" "\n"
        "Machine Anton at DESKTOP-QA77 id 76561198000000000 mail a.b@example.com\n"
        "NullReferenceException: test\n"
    )
    red, stats = redact_log.redact_text(sample, "Anton", "DESKTOP-QA77")
    if "Anton" in red or "DESKTOP-QA77" in red or "76561198000000000" in red:
        return fail("редакция оставила имя, компьютер или steamid")
    if "a.b@example.com" in red:
        return fail("редакция оставила почту")
    if "<user>" not in red or "<steamid>" not in red or "<email>" not in red:
        return fail("редакция не поставила метки")
    if stats["steamid64"] != 1 or stats["email"] != 1:
        return fail("счётчики редакции: {0}".format(stats))
    if "NullReferenceException" not in red:
        return fail("редакция съела текст исключения")

    root = Path(tempfile.mkdtemp(prefix="sublustrum-selfcheck-"))
    try:
        beta = root / "beta"
        sessions = beta / "sessions"
        session = sessions / "selfcheck"
        shots = session / "shots"
        shots.mkdir(parents=True)
        shutil.copy(str(BETA / "aspects.json"), str(beta / "aspects.json"))
        (shots / "1610-echophone-max.png").write_bytes(b"png")
        session_doc = {
            "session_id": "selfcheck",
            "charter": "04-echophone",
            "started_at": "2026-11-27T16:00:00+02:00",
            "os": "Windows 11",
            "cpu": "Example CPU",
            "ram_gb": 16,
            "gpus": ["Example GPU; driver 1.0"],
            "audio_devices": ["Headphones"],
            "audio_out": "headphones",
            "language": "ru",
            "preset": "high",
            "dlss": "off",
            "resolution": "1920x1080",
            "build_id": "example",
            "fps_note": "",
            "hitch_note": "",
            "notes": "заметка сессии",
            "coverage": [{"aspect": "echophone", "title": "Echophone", "state": "in-session"}],
        }
        bugs = [
            {
                "id": "SL-OK",
                "aspect": "echophone",
                "title": "Подтверждённый сигнал",
                "severity": "major",
                "language": "ru",
                "steps": ["Шаг один"],
                "expected": "Сигнал тот же",
                "actual": "Сигнал пропал",
                "evidence": ["shots/1610-echophone-max.png"],
                "anton_yes": True,
            },
            {
                "id": "SL-DRAFT",
                "aspect": "echophone",
                "title": "Черновик не для листа",
                "severity": "minor",
                "steps": ["Шаг"],
                "expected": "А",
                "actual": "Б",
                "anton_yes": False,
            },
            {
                "id": "SL-STRING",
                "aspect": "echophone",
                "title": "Строковое да не считается",
                "severity": "minor",
                "steps": [],
                "expected": "",
                "actual": "",
                "anton_yes": "yes",
            },
        ]
        (session / "session.json").write_text(
            json.dumps(session_doc, ensure_ascii=False), encoding="utf-8"
        )
        (session / "bugs.json").write_text(
            json.dumps(bugs, ensure_ascii=False), encoding="utf-8"
        )
        (session / "capture.json").write_text(
            json.dumps(
                {
                    "ended_at": "2026-11-27T16:40:00+02:00",
                    "log_status": "found",
                    "logs": [
                        {
                            "file": "logs/example.redacted.log",
                            "bytes": 12,
                            "redact_stats": {"user_path": 1, "steamid64": 0},
                        }
                    ],
                }
            ),
            encoding="utf-8",
        )
        report = build_report.build_report(session)
        html = report.read_text(encoding="utf-8")
        portfolio, _, drafts = html.partition("<section class=\"drafts\">")
        if "Подтверждённый сигнал" not in portfolio:
            return fail("подтверждённый тикет не в портфолио")
        if "Черновик не для листа" in portfolio or "Строковое да не считается" in portfolio:
            return fail("черновик попал в портфолио")
        if "Черновик не для листа" not in drafts:
            return fail("черновик потерян")
        if "anton_yes записан строкой" not in drafts:
            return fail("нет предупреждения про строковое да")
        if "кадры в секунду скрипт не считает" not in html:
            return fail("пустой замер производительности не помечен")
        if "Example CPU" not in html:
            return fail("железо не попало в отчёт")
        if "../sessions/selfcheck/shots/1610-echophone-max.png" not in html:
            return fail("кадр не ссылается на shots рядом с отчётом")
        (session / "hw_summary.json").write_text(
            json.dumps({
                "tool": "macmon",
                "interval_ms": 1000,
                "samples": 2,
                "metrics": [{
                    "id": "temp.cpu_temp_avg",
                    "label": "Температура CPU",
                    "unit": "°C",
                    "min": 40.0,
                    "avg": 44.5,
                    "max": 48.0,
                }],
                "fans": [{"name": "fan0", "rpm_min": 0, "rpm_avg": 0, "rpm_max": 0, "rpm_limit": 5779}],
            }),
            encoding="utf-8",
        )
        report = build_report.build_report(session)
        html = report.read_text(encoding="utf-8")
        if "Температура CPU" not in html or "44.5 °C" not in html:
            return fail("сводка датчиков не попала в отчёт")
        summary = hwmon.summarize([
            {"temp": {"cpu_temp_avg": 40, "gpu_temp_avg": 41}, "cpu_power": 1.0,
             "cpu_usage_pct": 0.2, "memory": {"ram_usage": 8 * 1024 ** 3},
             "fans": [{"name": "fan0", "rpm": 0, "max_rpm": 5000}]},
            {"temp": {"cpu_temp_avg": 50, "gpu_temp_avg": 51}, "cpu_power": 3.0,
             "cpu_usage_pct": 0.4, "memory": {"ram_usage": 10 * 1024 ** 3},
             "fans": [{"name": "fan0", "rpm": 1000, "max_rpm": 5000}]},
        ], 1000)
        cpu = [item for item in summary["metrics"] if item["id"] == "temp.cpu_temp_avg"][0]
        if abs(cpu["avg"] - 45.0) > 0.01 or abs(cpu["min"] - 40.0) > 0.01:
            return fail("сводка температуры считает не то")
        load = [item for item in summary["metrics"] if item["id"] == "cpu_usage_pct"][0]
        if abs(load["avg"] - 30.0) > 0.01:
            return fail("доля CPU не переведена в проценты")
        if summary["fans"][0]["rpm_max"] != 1000:
            return fail("обороты вентилятора не попали в сводку")
        print("ok " + str(report))
        return 0
    finally:
        shutil.rmtree(str(root), ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
