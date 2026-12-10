# -*- coding: utf-8 -*-
"""Смоук билда на Framework (CachyOS): запуск → меню → сохранение → сверка кадра → замер 60 с → вердикт.

  python3 scripts/linux_smoke.py check                 — всё ли на месте, ничего не запускает
  python3 scripts/linux_smoke.py ref menu|loaded       — снять эталонный кадр (игра на нужном экране)
  python3 scripts/linux_smoke.py save NAME             — забрать текущий набор сохранений из префикса в эталоны
  python3 scripts/linux_smoke.py click X Y | key NAME  — проверка ввода (координаты экрана)
  python3 scripts/linux_smoke.py run [--baseline] [--save NAME] [--reps 1]

Ответ на вопрос «не стал ли этот билд хуже» без ручного прохода. Эталоны и базовая линия машинные —
sessions/smoke-ref/ (в git не идёт). Прогон — sessions/smoke-<ГГГГММДД-ЧЧММСС>/: result.json, кадры этапов,
лог MangoHud, редкакнутый Player.log.

Сценарий — как bench.py на Windows: still 20 с, pan 20 с (поворот вправо и обратно), walk 20 с (W/S).
Запись кадров — MangoHud по F10 (конфиг linux_setup.py), снимки экрана — gpu-screen-recorder (KMS),
ввод — ydotool (uinput). Вердикт против базовой линии того же сохранения и пресета:
  FAIL — игра упала, меню или загрузка не узнаны, в Player.log исключение, которого не было в базовой линии,
         средний FPS ниже на 15 %+, 1% low ниже на 25 %+, заиканий на pan больше чем max(1,5×, +10/мин);
  WARN — то же на половине порогов; иначе PASS.
Коды выхода: 0 PASS, 1 FAIL, 2 WARN, 3 прогон не состоялся (нет эталонов, ввода, кадров).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))
import frames as fr  # noqa: E402
import linux_session as ls  # noqa: E402
import linux_steam as st  # noqa: E402
import redact_log  # noqa: E402

BETA = SCRIPT_DIR.parent
REF = BETA / "sessions" / "smoke-ref"
CONF = json.loads((SCRIPT_DIR / "smoke_linux.json").read_text(encoding="utf-8"))
MANGO_DIR = ls.VIDEO_ROOT / "mangohud"
SAVE_PAT = (".sub", ".old", ".bin")
# коды клавиш linux/input-event-codes.h
KEYS = {"ESC": 1, "ENTER": 28, "W": 17, "S": 31, "A": 30, "D": 32, "SPACE": 57, "E": 18, "F10": 68,
        "UP": 103, "DOWN": 108, "LEFTALT": 56, "F4": 62}
GW, GH = 192, 120  # сетка сравнения 16:10, клетка ≈ 13×13 точек экрана 2560×1600
EXC = re.compile(r"\b\w*(Exception|Error)\b(?!\s*=)")


# ---------- ввод и экран ----------

YDO_SOCKET = "/run/ydotoold.socket"  # системная служба ydotoold (см. RUNSHEET-linux.md, «Смоук билда»)
if Path(YDO_SOCKET).exists():
    os.environ.setdefault("YDOTOOL_SOCKET", YDO_SOCKET)


def ydo(*args):
    r = subprocess.run(["ydotool"] + [str(a) for a in args], capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError("ydotool {0}: {1}".format(" ".join(map(str, args)), r.stderr.strip()))


def key(name, hold=0.08):
    code = KEYS[name.upper()]
    ydo("key", "{0}:1".format(code))
    time.sleep(hold)
    ydo("key", "{0}:0".format(code))


def alt_f4():
    ydo("key", "56:1", "62:1", "62:0", "56:0")


def click(x, y):
    # в угол, потом к точке: на Wayland абсолютной позиции у uinput-мыши нет
    ydo("mousemove", "--absolute", "-x", x, "-y", y)
    time.sleep(0.4)
    ydo("mousemove", "-x", 1, "-y", 0)  # интерфейсу Unity нужно «войти» в кнопку
    time.sleep(0.3)
    ydo("click", "0xC0")


def hold_right(sec):
    ydo("click", "0x41")  # правая вниз
    time.sleep(sec)
    ydo("click", "0x81")  # правая вверх


def mouse_move(dx, dy=0):
    ydo("mousemove", "-x", dx, "-y", dy)


def shot(path):
    """Снимок экрана: gpu-screen-recorder умеет кадр в png (KMS, то же, что видит запись сессии)."""
    path = Path(path)
    r = subprocess.run(["gpu-screen-recorder", "-w", "screen", "-o", str(path)], capture_output=True, text=True, timeout=30)
    if r.returncode or not path.exists():
        subprocess.run(["spectacle", "-b", "-n", "-f", "-o", str(path)], capture_output=True, timeout=30)
    return path.exists()


def gray(path, w=GW, h=GH):
    import numpy as np
    raw = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", str(path), "-vf",
                          "scale={0}:{1},format=gray".format(w, h), "-frames:v", "1", "-f", "rawvideo", "-"],
                         capture_output=True).stdout
    return np.frombuffer(raw[:w * h], dtype=np.uint8).reshape(h, w).astype(np.float32)


def grab(tmp, w=GW, h=GH):
    return gray(tmp, w, h) if shot(tmp) else None


def box_scale(box, w, h):
    """box в долях экрана (0–1) → индексы сетки w×h."""
    x1, y1, x2, y2 = box
    return int(x1 * w), int(y1 * h), int(x2 * w), int(y2 * h)


def edge_corr(img, ref, box):
    """Сходство контуров в box: надписи меню дают ~1 на любом фоне, другие экраны — около 0 (как game_ui.edge_corr)."""
    import numpy as np
    x1, y1, x2, y2 = box_scale(box, img.shape[1], img.shape[0])

    def e(im):
        c = im[y1:y2, x1:x2]
        return (np.abs(np.diff(c, axis=1))[:-1, :] + np.abs(np.diff(c, axis=0))[:, :-1]).ravel()

    a, b = e(img), e(ref)
    if a.std() == 0 or b.std() == 0:
        return 0.0
    return float(np.corrcoef(a, b)[0, 1])


def mean_diff(a, b):
    return float(abs(a - b).mean())


# ---------- игра ----------

def game_pids():
    r = subprocess.run(["pgrep", "-f", r"Sublustrum\.exe"], capture_output=True, text=True)
    return [int(p) for p in r.stdout.split()]


def save_dir():
    pfx = st.prefix()
    if not pfx:
        return None
    return pfx / "drive_c" / "users" / "steamuser" / "AppData" / "LocalLow" / "Brickworks" / "Sublustrum Playtest"


def restore_saves(src, dst):
    keep = {f.name for f in src.iterdir()}
    dst.mkdir(parents=True, exist_ok=True)
    for f in dst.iterdir():
        if f.is_file() and (f.suffix in SAVE_PAT or f.name.startswith("meta_file")) and f.name not in keep:
            f.unlink()
    for f in src.iterdir():
        shutil.copy2(str(f), str(dst / f.name))


def close_game(timeout=40):
    if not game_pids():
        return
    try:
        alt_f4()
    except RuntimeError:
        pass
    t0 = time.time()
    while game_pids() and time.time() - t0 < timeout:
        time.sleep(1)
    if game_pids():
        subprocess.run(["pkill", "-f", r"Sublustrum\.exe"])
        time.sleep(5)
    time.sleep(2)


def is_menu(img, ref):
    return all(edge_corr(img, ref, b) > 0.6 for b in CONF["menu_boxes"])


# ---------- проверки ----------

def check(verbose=True):
    problems = []
    for tool in ("ydotool", "gpu-screen-recorder", "ffmpeg", "mangohud"):
        if not shutil.which(tool):
            problems.append("нет {0}".format(tool))
    if shutil.which("ydotool"):
        r = subprocess.run(["ydotool", "mousemove", "-x", "0", "-y", "0"], capture_output=True, text=True)
        if r.returncode or "failed" in (r.stderr or "").lower():
            problems.append("ydotoold не отвечает: {0}".format((r.stderr or "").strip()[:200]))
    try:
        import numpy  # noqa: F401
    except ImportError:
        problems.append("нет numpy (sudo pacman -S python-numpy)")
    man = st.manifest() or {}
    if not man:
        problems.append("плейтест {0} не установлен".format(st.PLAYTEST))
    if not save_dir() or not save_dir().is_dir():
        problems.append("в префиксе нет папки сохранений: игру ни разу не запускали на этой машине")
    for name in ("ref-menu.png", "ref-loaded.png"):
        if not (REF / name).exists():
            problems.append("нет эталона {0}: linux_smoke.py ref {1}".format(name, name[4:-4]))
    power = ls.power_state()
    if power.get("ac_online") is False:
        problems.append("ноутбук на батарее: APU режет мощность, цифры не сравнимы")
    if power.get("power_profile") and power["power_profile"] != "performance":
        problems.append("профиль питания {0}: powerprofilesctl set performance".format(power["power_profile"]))
    if verbose:
        print("buildid:", man.get("buildid", "?"), "| питание:", json.dumps(power, ensure_ascii=False))
        for p in problems:
            print("НЕТ  " + p)
        print("ok" if not problems else "проблем: {0}".format(len(problems)))
    return problems, man.get("buildid", ""), power


# ---------- замер ----------

def phases(out, reps, pan_px, phase_sec):
    """Сценарий bench.py: still / pan / walk. Время фаз по стене — в phases.jsonl."""
    rows = []
    for rep in range(1, reps + 1):
        for name in ("still", "pan", "walk"):
            start = datetime.now().astimezone()
            if name == "still":
                time.sleep(phase_sec)
            elif name == "pan":
                steps = int(phase_sec / 2 / 0.05)
                for sign in (1, -1):
                    for _ in range(steps):
                        mouse_move(sign * pan_px // steps)
                        time.sleep(0.05)
            else:
                for _ in range(int(phase_sec / 4)):
                    key("W", 2.0)
                    key("S", 2.0)
            rows.append({"rep": rep, "phase": name, "start": start.isoformat(), "end": datetime.now().astimezone().isoformat()})
    (out / "phases.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    return rows


def phase_stats(frames, rows):
    """Фазы по правилу замера (frames.window_stats): те же цифры, что в bench_report.py и тикете SL-001."""
    res = {}
    for name in ("still", "pan", "walk"):
        sel = []
        for r in rows:
            if r["phase"] == name:
                sel += fr.in_window(frames, *fr.phase_window(r["start"], r["end"]))
        res[name] = fr.window_stats([x["ms"] for x in sel]) or {"frames": len(sel)}
    return res


def verdict(cur, base, new_exc):
    reasons, warns = [], []
    if new_exc:
        reasons.append("новые исключения в Player.log: {0}".format(", ".join(sorted(new_exc))[:300]))
    if not base:
        return ("FAIL" if reasons else "PASS"), reasons + ["базовой линии нет — прогон сравнивать не с чем"]
    for name in ("still", "pan", "walk"):
        c, b = cur.get(name, {}), base.get(name, {})
        if not c.get("frames") or not b.get("frames"):
            continue
        for key_, lim, label in (("fps", 0.15, "средний FPS"), ("low1_fps", 0.25, "1% low")):
            drop = 1 - c[key_] / b[key_] if b[key_] else 0
            msg = "{0}: {1} {2} → {3} ({4:+.0f} %)".format(name, label, b[key_], c[key_], -drop * 100)
            if drop >= lim:
                reasons.append(msg)
            elif drop >= lim / 2:
                warns.append(msg)
        cs, bs = c.get("hitches_per_min") or 0, b.get("hitches_per_min") or 0
        msg = "{0}: заиканий/мин {1} → {2}".format(name, bs, cs)
        if cs > max(bs * 1.5, bs + 10):
            reasons.append(msg)
        elif cs > max(bs * 1.25, bs + 5):
            warns.append(msg)
    if reasons:
        return "FAIL", reasons + warns
    return ("WARN" if warns else "PASS"), warns


def exceptions(path):
    if not path or not path.exists():
        return set()
    return {m.group(0) for m in EXC.finditer(path.read_text(encoding="utf-8", errors="replace"))}


def fail_early(out, result, why, shot_name=None):
    if shot_name:
        shot(out / "shot-{0}.png".format(shot_name))
    result.update(verdict="FAIL", reasons=[why])
    ls.write_json(out / "result.json", result)
    print("FAIL", why)
    close_game()
    return 1


def run(args):
    problems, buildid, power = check(verbose=False)
    if problems:
        for p in problems:
            print("НЕТ  " + p)
        return 3
    started = datetime.now().astimezone()
    out = BETA / "sessions" / ("smoke-" + started.strftime("%Y%m%d-%H%M%S"))
    out.mkdir(parents=True)
    tmp = out / "_grab.png"
    result = {"started": started.isoformat(timespec="seconds"), "buildid": buildid, "power": power,
              "save": args.save, "preset": CONF.get("preset", ""), "reps": args.reps, "gpu": ls.gpus(), "display": ls.display()}
    menu_ref = gray(REF / "ref-menu.png", 960, 600)
    loaded_ref = gray(REF / "ref-loaded.png")

    close_game()
    if args.save:
        src = REF / "saves" / args.save
        if not src.is_dir():
            print("нет набора сохранений", src)
            return 3
        restore_saves(src, save_dir())

    subprocess.Popen(["steam", "steam://rungameid/" + st.PLAYTEST], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    t0 = time.time()
    while not game_pids() and time.time() - t0 < 120:
        time.sleep(2)
    if not game_pids():
        return fail_early(out, result, "процесс игры не появился за 120 с")
    result["t_process_s"] = round(time.time() - t0)

    # заставка пропускается удержанием правой кнопки (как на Windows), пока не узнано меню
    t1 = time.time()
    while time.time() - t1 < 300:
        if not game_pids():
            return fail_early(out, result, "игра закрылась до меню")
        img = grab(tmp, 960, 600)
        if img is not None and is_menu(img, menu_ref):
            break
        hold_right(3)
        time.sleep(2)
    else:
        return fail_early(out, result, "главное меню не узнано за 300 с", "menu-fail")
    result["t_menu_s"] = round(time.time() - t0)
    time.sleep(2)
    shot(out / "shot-menu.png")

    for _ in range(4):
        if CONF.get("continue_key"):
            key(CONF["continue_key"])
        else:
            click(*CONF["continue_xy"])
        time.sleep(6)
        img = grab(tmp, 960, 600)
        if img is not None and not is_menu(img, menu_ref):
            break
    t2 = time.time()
    best = 999.0
    while time.time() - t2 < 120:
        if not game_pids():
            return fail_early(out, result, "игра закрылась во время загрузки")
        img = grab(tmp)
        if img is not None:
            best = min(best, mean_diff(img, loaded_ref))
            if best < CONF["loaded_max_diff"]:
                break
        time.sleep(3)
    else:
        return fail_early(out, result, "сохранение не загрузилось (разница с эталоном {0:.0f})".format(best), "load-fail")
    result["t_loaded_s"] = round(time.time() - t0)
    result["loaded_diff"] = round(best, 1)
    time.sleep(CONF.get("settle_s", 8))
    shot(out / "shot-loaded.png")

    mango_before = set(MANGO_DIR.glob("*.csv")) if MANGO_DIR.is_dir() else set()
    key("F10")
    time.sleep(1)
    rows = phases(out, args.reps, CONF["pan_px"], CONF.get("phase_s", 20))
    key("F10")
    time.sleep(2)
    shot(out / "shot-end.png")
    alive = bool(game_pids())
    close_game()
    tmp.unlink(missing_ok=True)

    video = out / "video"
    video.mkdir()
    new = [p for p in sorted(MANGO_DIR.glob("*.csv")) if p not in mango_before and not p.name.endswith("_summary.csv")]
    for src in new:
        shutil.copy2(str(src), str(video / ("mangohud-" + src.name)))
        ls.convert_mangohud(src, video)
    frames = fr.load_frames(video)
    result["frames"] = len(frames)

    player = save_dir() / "Player.log"
    if player.exists():
        logs = out / "logs"
        logs.mkdir()
        redact_log.redact_file(str(player), str(logs / "Player.log"), os.environ.get("USER", ""), os.uname().nodename.split(".")[0])
    result["exceptions"] = sorted(exceptions(player))

    if not alive:
        result.update(verdict="FAIL", reasons=["игра упала во время замера"])
    elif len(frames) < 100:
        result.update(verdict="FAIL", reasons=["MangoHud не записал кадры (F10) — замер недействителен"])
        ls.write_json(out / "result.json", result)
        print(result["reasons"][0])
        return 3
    else:
        result["phases"] = phase_stats(frames, rows)
        base_path = REF / "baseline-{0}.json".format(args.save or "continue")
        base = json.loads(base_path.read_text(encoding="utf-8")) if base_path.exists() else None
        new_exc = set(result["exceptions"]) - set(base.get("exceptions", [])) if base else set()
        v, why = verdict(result["phases"], base and base["phases"], new_exc)
        result.update(verdict=v, reasons=why, baseline=base and {"buildid": base["buildid"], "started": base["started"]})
        if args.baseline:
            ls.write_json(base_path, result)
            print("базовая линия записана:", base_path.name)
    ls.write_json(out / "result.json", result)

    print("\nСмоук {0}, билд {1}: {2}".format(out.name, buildid, result["verdict"]))
    for name, s in (result.get("phases") or {}).items():
        if s.get("frames"):
            print("  {0:5}  {1:6} к/с  1% low {2:6}  худший {3:6} мс  заиканий/мин {4}".format(
                name, s["fps"], s["low1_fps"], s["max_ms"], s["hitches_per_min"]))
    for r in result.get("reasons", []):
        print("  - " + r)
    return {"PASS": 0, "FAIL": 1, "WARN": 2}[result["verdict"]]


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check")
    p = sub.add_parser("ref")
    p.add_argument("which", choices=["menu", "loaded"])
    p = sub.add_parser("save")
    p.add_argument("name")
    p = sub.add_parser("click")
    p.add_argument("x", type=int)
    p.add_argument("y", type=int)
    p = sub.add_parser("key")
    p.add_argument("name")
    p = sub.add_parser("run")
    p.add_argument("--baseline", action="store_true", help="записать этот прогон базовой линией")
    p.add_argument("--save", default="", help="набор из sessions/smoke-ref/saves/; без него — то, что в слоте «Продолжить»")
    p.add_argument("--reps", type=int, default=1)
    args = ap.parse_args(argv)

    if args.cmd == "check":
        return 1 if check()[0] else 0
    if args.cmd == "ref":
        REF.mkdir(parents=True, exist_ok=True)
        time.sleep(3)  # успеть вернуться в окно игры
        ok = shot(REF / "ref-{0}.png".format(args.which))
        print(REF / "ref-{0}.png".format(args.which) if ok else "снимок не получился")
        return 0 if ok else 1
    if args.cmd == "save":
        src, dst = save_dir(), REF / "saves" / args.name
        if not src or not src.is_dir():
            print("нет папки сохранений в префиксе")
            return 1
        dst.mkdir(parents=True, exist_ok=True)
        n = 0
        for f in src.iterdir():
            if f.is_file() and (f.suffix in SAVE_PAT or f.name.startswith("meta_file")):
                shutil.copy2(str(f), str(dst / f.name))
                n += 1
        print("{0}: {1} файлов".format(dst, n))
        return 0
    if args.cmd == "click":
        time.sleep(3)
        click(args.x, args.y)
        return 0
    if args.cmd == "key":
        time.sleep(3)
        key(args.name)
        return 0
    return run(args)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
