"""Мелкие действия с окном игры для замера: снимок экрана, клик, клавиша, вывести игру на передний план.

  py -3 scripts/game_ui.py shot <файл.png> [--width 960]
  py -3 scripts/game_ui.py click X Y            — координаты экрана 1920x1080
  py -3 scripts/game_ui.py key ESC|ENTER|W|S|SPACE|F5|F9 [--hold сек]
  py -3 scripts/game_ui.py move DX DY           — относительное движение мыши (камера)
  py -3 scripts/game_ui.py focus [Sublustrum.exe]

Снимок — ddagrab ffmpeg (то же, что видит запись). Ввод — SendInput, как в bench.py.
"""
from __future__ import annotations

import ctypes
import subprocess
import sys
import time
from ctypes import wintypes
from pathlib import Path

import psutil

from bench import INPUT, INPUT_MOUSE, MOUSEINPUT, key, mouse_move, send

user32 = ctypes.WinDLL("user32", use_last_error=True)
FFMPEG = Path.home() / "tools/ffmpeg/bin/ffmpeg.exe"
SC = {"ESC": 0x01, "ENTER": 0x1C, "W": 0x11, "S": 0x1F, "A": 0x1E, "D": 0x20, "SPACE": 0x39, "E": 0x12,
      "F5": 0x3F, "F9": 0x43, "TAB": 0x0F, "UP": 0x48, "DOWN": 0x50}
MOUSEEVENTF_ABSOLUTE, MOUSEEVENTF_MOVE, LDOWN, LUP = 0x8000, 0x0001, 0x0002, 0x0004


def shot(path: str, width: int = 960):
    subprocess.run([str(FFMPEG), "-hide_banner", "-loglevel", "error", "-y", "-init_hw_device", "d3d11va=dx",
                    "-filter_hw_device", "dx", "-f", "lavfi", "-i", "ddagrab=output_idx=0:framerate=10",
                    "-vf", f"hwdownload,format=bgra,scale={width}:-1", "-frames:v", "1", path], check=True)


GW, GH = 192, 108  # сетка сравнения картинок: 1 клетка = 10x10 точек экрана


def _gray(args):
    import numpy as np
    raw = subprocess.run([str(FFMPEG), "-hide_banner", "-loglevel", "error"] + args, capture_output=True).stdout
    return np.frombuffer(raw[:GW * GH], dtype=np.uint8).reshape(GH, GW).astype(np.float32)


def grab_gray():
    """Экран сейчас, серый 192x108."""
    return _gray(["-init_hw_device", "d3d11va=dx", "-filter_hw_device", "dx", "-f", "lavfi", "-i",
                  "ddagrab=output_idx=0:framerate=10", "-vf", f"hwdownload,format=bgra,scale={GW}:{GH},format=gray",
                  "-frames:v", "1", "-f", "rawvideo", "-"])


def load_gray(path: str):
    return _gray(["-i", path, "-vf", f"scale={GW}:{GH},format=gray", "-frames:v", "1", "-f", "rawvideo", "-"])


def diff(a, b, box=None):
    """Средняя разница яркости (0–255) в прямоугольнике box=(x1, y1, x2, y2) в точках экрана 1920x1080."""
    if box:
        x1, y1, x2, y2 = (v // 10 for v in box)
        a, b = a[y1:y2, x1:x2], b[y1:y2, x1:x2]
    return float(abs(a - b).mean())


HW, HH = 960, 540  # для узнавания надписей нужна половина разрешения, не 1/10


def _gray_hr(args):
    import numpy as np
    raw = subprocess.run([str(FFMPEG), "-hide_banner", "-loglevel", "error"] + args, capture_output=True).stdout
    return np.frombuffer(raw[:HW * HH], dtype=np.uint8).reshape(HH, HW).astype(np.float32)


def grab_hr():
    return _gray_hr(["-init_hw_device", "d3d11va=dx", "-filter_hw_device", "dx", "-f", "lavfi", "-i",
                     "ddagrab=output_idx=0:framerate=10", "-vf", f"hwdownload,format=bgra,scale={HW}:{HH},format=gray",
                     "-frames:v", "1", "-f", "rawvideo", "-"])


def load_hr(path: str):
    return _gray_hr(["-i", path, "-vf", f"scale={HW}:{HH},format=gray", "-frames:v", "1", "-f", "rawvideo", "-"])


def edge_corr(img, ref, box):
    """Сходство контуров (корреляция перепадов яркости) в box — координаты экрана 1920x1080.
    Надписи меню дают ~1 на любом фоне, другие экраны — около 0."""
    import numpy as np
    x1, y1, x2, y2 = (v // 2 for v in box)

    def e(im):
        c = im[y1:y2, x1:x2]
        return (np.abs(np.diff(c, axis=1))[:-1, :] + np.abs(np.diff(c, axis=0))[:, :-1]).ravel()

    a, b = e(img), e(ref)
    if a.std() == 0 or b.std() == 0:
        return 0.0
    return float(np.corrcoef(a, b)[0, 1])


def click(x: int, y: int):
    ax, ay = int(x * 65535 / 1919), int(y * 65535 / 1079)
    # наведение, пауза (интерфейсу Unity нужно «войти» в кнопку), нажатие, отпускание
    for flags, wait in ((MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE, 0.4), (MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE, 0.3),
                        (LDOWN | MOUSEEVENTF_ABSOLUTE, 0.12), (LUP | MOUSEEVENTF_ABSOLUTE, 0.05)):
        i = INPUT(type=INPUT_MOUSE)
        i.u.mi = MOUSEINPUT(ax + (1 if wait == 0.3 else 0), ay, 0, flags, 0, 0)
        send(i)
        time.sleep(wait)


def focus(exe: str = "Sublustrum.exe") -> bool:
    pids = {p.pid for p in psutil.process_iter(["name"]) if (p.info["name"] or "").lower() == exe.lower()}
    found = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(hwnd, _):
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value in pids and user32.IsWindowVisible(hwnd):
            found.append(hwnd)
        return True

    user32.EnumWindows(cb, 0)
    if not found:
        return False
    hwnd = found[0]
    # Alt нажатием снимает запрет Windows на смену переднего окна чужим процессом
    user32.keybd_event(0x12, 0, 0, 0)
    user32.keybd_event(0x12, 0, 2, 0)
    user32.ShowWindow(hwnd, 9)
    return bool(user32.SetForegroundWindow(hwnd))


def main() -> int:
    a = sys.argv[1:]
    if not a:
        print(__doc__)
        return 2
    if a[0] == "shot":
        shot(a[1], int(a[3]) if len(a) > 3 and a[2] == "--width" else 960)
    elif a[0] == "click":
        click(int(a[1]), int(a[2]))
    elif a[0] == "key":
        hold = float(a[3]) if len(a) > 3 and a[2] == "--hold" else 0.08
        key(SC[a[1].upper()], False)
        time.sleep(hold)
        key(SC[a[1].upper()], True)
    elif a[0] == "move":
        mouse_move(int(a[1]), int(a[2]))
    elif a[0] == "focus":
        print(focus(a[1] if len(a) > 1 else "Sublustrum.exe"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
