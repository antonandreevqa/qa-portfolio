"""Прогон одного варианта замера целиком: настройки -> сохранение -> запуск -> «Продолжить» -> bench.py.

  py -3 scripts/bench_run.py sessions/<id> <вариант> [--stage all|menu|bench] [--reps 2]

  --stage menu  — остановиться в главном меню (для ручных настроек, например трассировки лучей);
  --stage bench — игра уже в главном меню: «Продолжить» и замер.

Сохранение — sessions/<id>/saves/greenhouse (копия набора файлов на момент нужного сохранения);
перед каждым запуском набор возвращается в папку игры, лишние слоты, созданные во время прогона, убираются.
Пункты меню (экран 1920x1080): «Продолжить» (300, 374). Заставка пропускается удержанием правой кнопки мыши,
главное меню узнаётся по баннеру «Добавьте в желаемое» (эталон bench/ref-menu.png), загрузка — по сходству
кадра с bench/ref-loaded.png. Не узнал — снимок shot-*-fail.png и выход с ошибкой, замер не идёт.
Скриншоты этапов — bench/<вариант>/shot-*.png, чтобы проверить, что игра была там, где надо.
Параллельно пишутся proc_mon.py и log_tail.py в bench/<вариант>/.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import psutil

import game_ui
from bench import key

HERE = Path(__file__).resolve().parent
GAME_DIR = Path(os.environ["USERPROFILE"]) / "AppData/LocalLow/Brickworks/Sublustrum Playtest"
STEAM = Path(r"c:\steam\steam.exe")
APP = "4191280"
PYW = Path(os.environ["LOCALAPPDATA"]) / "Programs/Python/Python312/pythonw.exe"
CONTINUE = (300, 374)
PRESENTMON = Path(r"C:\Program Files\Intel\PresentMon\PresentMonApplication\PresentMon.exe")
SAVE_PAT = (".sub", ".old", ".bin")


def game():
    return next((p for p in psutil.process_iter(["name"]) if (p.info["name"] or "").lower() == "sublustrum.exe"), None)


def close_game():
    p = game()
    if not p:
        return
    subprocess.run(["powershell", "-NoProfile", "-Command",
                    f"$g=Get-Process -Id {p.pid} -EA SilentlyContinue; if($g){{$null=$g.CloseMainWindow()}}"])
    try:
        p.wait(40)
    except psutil.TimeoutExpired:
        p.kill()
        p.wait(10)
    time.sleep(2)


def restart_presentmon():
    """Приложение PresentMon берёт целью игру, запущенную после него; после перезапуска игры (03.12, Titan X)
    цель терялась и F10 писал пустой pmcap. Поэтому перед каждым запуском игры приложение перезапускается
    (служба PresentMonService остаётся)."""
    for p in psutil.process_iter(["name"]):
        if (p.info["name"] or "").lower() in ("presentmon.exe", "presentmonui.exe"):
            try:
                p.kill()
            except psutil.Error:
                pass
    time.sleep(3)
    # манифест PresentMon.exe просит права администратора (UAC); запись ведёт служба, приложению они не нужны
    subprocess.Popen([str(PRESENTMON)], cwd=str(PRESENTMON.parent), env={**os.environ, "__COMPAT_LAYER": "RunAsInvoker"})
    time.sleep(10)


def pmcap_frames(out: Path) -> dict:
    """Строк кадров в каждом pmcap этого прогона (без заголовка)."""
    res = {}
    for f in sorted(out.glob("pmcap-*.csv")):
        with f.open(encoding="utf-8-sig", errors="replace") as fh:
            res[f.name] = max(0, sum(1 for _ in fh) - 1)
    return res


def restore_saves(src: Path):
    keep = {f.name for f in src.iterdir()}
    for f in GAME_DIR.iterdir():
        if f.is_file() and (f.suffix in SAVE_PAT or f.name.startswith("meta_file")) and f.name not in keep:
            f.unlink()
    for f in src.iterdir():
        shutil.copy2(f, GAME_DIR / f.name)


def wait_window(timeout=120):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if game() and game_ui.focus():
            return True
        time.sleep(2)
    return False


def hold_space(sec=3.0):
    """Пропуск заставки: удержание правой кнопки мыши (так пропускает игра)."""
    from bench import INPUT, INPUT_MOUSE, MOUSEINPUT, send
    for flags, wait in ((0x0008, sec), (0x0010, 0.1)):  # RIGHTDOWN, RIGHTUP
        i = INPUT(type=INPUT_MOUSE)
        i.u.mi = MOUSEINPUT(0, 0, 0, flags, 0, 0)
        send(i)
        time.sleep(wait)


WISH = (1440, 170, 1840, 260)  # баннер «Добавьте в желаемое» — есть только в главном меню
FEEDBACK = (1450, 720, 1830, 900)  # «Отзыв о плейтесте»


def is_menu(img, ref):
    # по контурам надписей (фон меню каждый раз разный): меню ~0,99, заставка и игра ~0
    return game_ui.edge_corr(img, ref, WISH) > 0.6 and game_ui.edge_corr(img, ref, FEEDBACK) > 0.6


def wait_menu(ref, timeout=300):
    """Пролистывает заставку удержанием пробела, пока не появится главное меню."""
    t0 = time.time()
    while time.time() - t0 < timeout:
        if is_menu(game_ui.grab_hr(), ref):
            return True
        game_ui.focus()
        hold_space(3)
        time.sleep(2)
    return False


def wait_loaded(ref, timeout=120):
    t0 = time.time()
    best = 999.0
    while time.time() - t0 < timeout:
        d = game_ui.diff(game_ui.grab_gray(), ref)
        best = min(best, d)
        if d < 35:
            return True, d
        time.sleep(3)
    return False, best


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("session")
    ap.add_argument("variant")
    ap.add_argument("--stage", default="all", choices=["all", "menu", "bench"])
    ap.add_argument("--reps", type=int, default=2)
    ap.add_argument("--pan-px", type=int, default=7000)
    ap.add_argument("--load-wait", type=float, default=25)
    ap.add_argument("--tag", default="", help="суффикс папки: повтор того же варианта, например _2")
    ap.add_argument("--no-wpr", action="store_true")
    args = ap.parse_args()
    sess = Path(args.session).resolve()
    out = sess / "bench" / (args.variant + args.tag)
    out.mkdir(parents=True, exist_ok=True)
    variants = json.loads((HERE / "bench_variants.json").read_text(encoding="utf-8"))
    v = variants["variants"][args.variant]
    shot = lambda name: game_ui.shot(str(out / f"shot-{name}.png"))

    if v.get("power"):
        subprocess.run(["powercfg", "/setactive", v["power"]], check=True)
    try:
        return run(args, sess, out, v, shot)
    finally:
        if v.get("power"):
            subprocess.run(["powercfg", "/setactive", "SCHEME_BALANCED"])


def run(args, sess, out, v, shot) -> int:
    if args.stage in ("all", "menu"):
        close_game()
        subprocess.run([sys.executable, str(HERE / "bench_prefs.py"), "variant", str(HERE / "bench_variants.json"),
                        args.variant], check=True)
        restore_saves(sess / "saves" / "greenhouse")
        restart_presentmon()
        launch = [str(STEAM), "-applaunch", APP] + ([v["launch"]] if v.get("launch") else [])
        subprocess.Popen(launch)
        if not wait_window():
            print("окно игры не появилось")
            return 1
        time.sleep(10)
        if not wait_menu(game_ui.load_hr(str(sess / "bench" / "ref-menu.png"))):
            shot("menu-fail")
            print("главное меню не появилось")
            return 1
        time.sleep(2)
        shot("menu")
        if args.stage == "menu":
            print("в главном меню")
            return 0

    menu_ref = game_ui.load_hr(str(sess / "bench" / "ref-menu.png"))
    for attempt in range(4):
        game_ui.focus()
        time.sleep(3)
        game_ui.click(*CONTINUE)
        time.sleep(6)
        if not is_menu(game_ui.grab_hr(), menu_ref):
            break  # меню ушло — пошла загрузка
    ok, d = wait_loaded(game_ui.load_gray(str(sess / "bench" / "ref-loaded.png")))
    if not ok:
        shot("load-fail")
        print(f"оранжерея не загрузилась (разница с эталоном {d:.0f})")
        return 1
    time.sleep(8)  # догрузка после появления картинки
    shot("loaded")
    procs = [subprocess.Popen([str(PYW), str(HERE / "proc_mon.py"), "--out", str(out)]),
             subprocess.Popen([str(PYW), str(HERE / "log_tail.py"), "--out", str(out / "logtimes.csv")])]
    time.sleep(3)
    game_ui.focus()
    r = subprocess.run([sys.executable, str(HERE / "bench.py"), "--out", str(out), "--reps", str(args.reps),
                        "--pan-px", str(args.pan_px), "--countdown", "1"] + (["--no-wpr"] if args.no_wpr else []))
    shot("end")
    for p in procs:
        p.kill()
    counts = pmcap_frames(out)
    print("кадров в pmcap:", counts)
    if not counts or min(counts.values()) < 100:
        print("PresentMon не записал кадры — замер недействителен")
        return 3
    return r.returncode


if __name__ == "__main__":
    raise SystemExit(main())
