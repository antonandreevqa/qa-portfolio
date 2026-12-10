"""Повторяемый замер на сохранении: один и тот же сценарий камеры и шага, запись PresentMon и трасса WPR.

  py -3 scripts/bench.py --out sessions/<id>/bench/<вариант> [--reps 2] [--no-wpr] [--dry-run]

Перед запуском: игра запущена, загружено нужное сохранение, персонаж стоит, окно игры активно,
меню закрыто. Настройки варианта уже выставлены (bench_prefs.py или вручную).

Сценарий одного повтора (60 с, ввод через SendInput — одинаковый от раза к разу):
  still  20 с — стоим, мышь не трогаем;
  pan    20 с — поворот камеры вправо равными шагами (--pan-px за всю фазу), потом столько же влево;
  walk   20 с — W 2 с / S 2 с, пять раз.

На каждый повтор:
  F10 — старт записи PresentMon; ждём, пока в Documents\\PresentMon\\Captures появится новый файл
        или вырастет число файлов после стопа (проверка, что запись действительно пошла);
  WPR (по умолчанию только на последнем повторе) — задача Sublustrum-WPR-Start/Stop (scripts/Install-WprTasks.ps1), трасса копируется в <out>/repN.etl;
  phases.jsonl — {rep, phase, start, end} по времени стены.
После всех повторов копирует новые pmcap-*.csv в <out>.
"""
from __future__ import annotations

import argparse
import ctypes
import json
import shutil
import subprocess
import time
from ctypes import wintypes
from datetime import datetime
from pathlib import Path

user32 = ctypes.WinDLL("user32", use_last_error=True)
CAPTURES = Path.home() / "Documents" / "PresentMon" / "Captures"
WPR_DIR = Path(r"F:\sublustrum-video\wpr")

INPUT_MOUSE, INPUT_KEYBOARD = 0, 1
MOUSEEVENTF_MOVE = 0x0001
KEYEVENTF_SCANCODE, KEYEVENTF_KEYUP = 0x0008, 0x0002
SC = {"W": 0x11, "S": 0x1F}
VK_F10 = 0x79


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class _U(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("pad", ctypes.c_byte * 32)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _U)]


def send(*inputs):
    arr = (INPUT * len(inputs))(*inputs)
    user32.SendInput(len(inputs), arr, ctypes.sizeof(INPUT))


def mouse_move(dx: int, dy: int = 0):
    i = INPUT(type=INPUT_MOUSE)
    i.u.mi = MOUSEINPUT(dx, dy, 0, MOUSEEVENTF_MOVE, 0, 0)
    send(i)


def key(sc: int, up: bool):
    i = INPUT(type=INPUT_KEYBOARD)
    i.u.ki = KEYBDINPUT(0, sc, KEYEVENTF_SCANCODE | (KEYEVENTF_KEYUP if up else 0), 0, 0)
    send(i)


def f10():
    # глобальная горячая клавиша PresentMon; так же, как в сессиях
    user32.keybd_event(VK_F10, 0, 0, 0)
    time.sleep(0.08)
    user32.keybd_event(VK_F10, 0, 2, 0)


def now():
    return datetime.now().astimezone().isoformat(timespec="milliseconds")


def captures():
    return {p.name: p.stat().st_size for p in CAPTURES.glob("pmcap-*.csv")} if CAPTURES.exists() else {}


def run_task(name: str):
    subprocess.run(["schtasks", "/run", "/tn", name], capture_output=True)


def wait_task(name: str, timeout: float = 300):
    t0 = time.time()
    while time.time() - t0 < timeout:
        r = subprocess.run(["schtasks", "/query", "/tn", name, "/fo", "csv", "/nh"], capture_output=True, text=True)
        if "Running" not in r.stdout and "Выполняется" not in r.stdout:
            return True
        time.sleep(1)
    return False


def phase_still(sec: float):
    time.sleep(sec)


def phase_pan(sec: float, total_px: int):
    steps = int(sec * 100)  # 100 шагов в секунду
    half = steps // 2
    per = total_px / half
    acc = 0.0
    for k in range(steps):
        acc += per if k < half else -per
        dx = int(acc)
        acc -= dx
        if dx:
            mouse_move(dx)
        time.sleep(0.01)


def phase_walk(sec: float):
    t_end = time.time() + sec
    while time.time() < t_end:
        for sc in (SC["W"], SC["S"]):
            key(sc, False)
            time.sleep(min(2.0, max(0.0, t_end - time.time())))
            key(sc, True)
            if time.time() >= t_end:
                break


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--reps", type=int, default=2)
    ap.add_argument("--phase-sec", type=float, default=20.0)
    ap.add_argument("--pan-px", type=int, default=3000, help="сдвиг мыши за половину фазы pan")
    ap.add_argument("--no-wpr", action="store_true")
    ap.add_argument("--wpr-all", action="store_true",
                    help="трасса на каждом повторе; по умолчанию только на последнем, чтобы цифры первых были без её цены")
    ap.add_argument("--countdown", type=float, default=3.0, help="пауза перед стартом, чтобы переключиться в игру")
    ap.add_argument("--dry-run", action="store_true", help="без F10 и WPR, только ввод")
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    log = (out / "phases.jsonl").open("a", encoding="utf-8")
    before = captures()
    time.sleep(args.countdown)

    for rep in range(1, args.reps + 1):
        wpr = not args.no_wpr and (args.wpr_all or rep == args.reps)
        if not args.dry_run:
            if wpr:
                run_task("Sublustrum-WPR-Start")
                time.sleep(3)
            f10()
            time.sleep(1.5)
        status = {"rep": rep, "f10_start": now(), "wpr": wpr}
        for phase, fn in (("still", lambda: phase_still(args.phase_sec)),
                          ("pan", lambda: phase_pan(args.phase_sec, args.pan_px)),
                          ("walk", lambda: phase_walk(args.phase_sec))):
            start = now()
            fn()
            log.write(json.dumps({"rep": rep, "phase": phase, "start": start, "end": now()}) + "\n")
            log.flush()
        if not args.dry_run:
            f10()
            time.sleep(3)
            after = captures()
            new = [n for n in after if n not in before and not n.endswith("-stats.csv")]
            status["pmcap_new"] = new
            if not new:
                status["warning"] = "PresentMon не записал файл: F10 не включил запись"
            if wpr:
                run_task("Sublustrum-WPR-Stop")
                time.sleep(2)
                ok = wait_task("Sublustrum-WPR-Stop")
                etl = WPR_DIR / "last.etl"
                if ok and etl.exists():
                    shutil.move(str(etl), str(out / f"rep{rep}.etl"))
                    status["etl"] = f"rep{rep}.etl"
                else:
                    status["warning_wpr"] = "трасса не сохранилась"
            for n in new:
                shutil.copy2(CAPTURES / n, out / n)
            before = captures()
        log.write(json.dumps(status, ensure_ascii=False) + "\n")
        log.flush()
        print(json.dumps(status, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
