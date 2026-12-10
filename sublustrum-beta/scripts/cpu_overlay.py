"""Оверлей и лог загрузки потоков и температуры CPU для сессии на Windows.

Отдельное окно поверх игры (как у PresentMon), не хук: прозрачное, клики проходят насквозь,
в окно не переключается. Правый верхний угол.

Сетка 8x8 = 64 логических потока Threadripper 3970X. Строка — один CCX (4 ядра x 2 потока SMT),
две строки — один CCD. Видно, сидит ли игра на одном CCX и есть ли один поток на 100 %:
Unity-поток кочует между ядрами, поэтому важен не «какое ядро», а «самый загруженный поток».

Температура — из CSV-лога LibreHardwareMonitor (Program Files\\LibreHardwareMonitor,
LibreHardwareMonitorLog-ГГГГ-ММ-ДД.csv, строка раз в секунду). Сети нет: веб-сервер LHM выключен.
Если лога нет или последняя строка старше 5 секунд, температура не показывается и в лог пишется пусто.

Лог: --log путь.csv, строка раз в --interval секунд:
WallTime, Max, Avg, Over90, MaxThread, Tctl, CcdMax, T00..T63.

Остановка: Stop-Process по PID. Каждая строка лога сразу сбрасывается на диск.
"""
from __future__ import annotations

import argparse
import csv
import ctypes
import io
import tkinter as tk
from datetime import datetime
from pathlib import Path

import psutil

CELL, GAP, PAD = 9, 2, 5
FONT = ("Segoe UI", 7)
KEY = "#010203"  # цвет, который окно делает полностью прозрачным
LHM_DIR = Path(r"C:\Program Files\LibreHardwareMonitor")


def color(load: float) -> str:
    # 0 % — тёмно-синий, 50 % — жёлтый, 100 % — красный
    x = max(0.0, min(load, 100.0)) / 100.0
    if x < 0.5:
        t = x / 0.5
        r, g, b = int(40 + t * 215), int(60 + t * 150), int(110 - t * 80)
    else:
        t = (x - 0.5) / 0.5
        r, g, b = 255, int(210 - t * 170), int(30 + t * 10)
    return f"#{r:02x}{g:02x}{b:02x}"


class LhmLog:
    """Последняя строка дневного лога LibreHardwareMonitor: Tctl и максимум по CCD."""

    def __init__(self, folder: Path):
        self.folder = folder
        self.path = None
        self.idx = {}

    def _open_header(self, path: Path) -> None:
        with path.open(encoding="utf-8-sig", errors="replace", newline="") as fh:
            fh.readline()  # строка идентификаторов
            names = next(csv.reader([fh.readline()]), [])
        self.idx = {}
        for i, name in enumerate(names):
            if name == "Core (Tctl/Tdie)":
                self.idx["tctl"] = i
            elif name == "CCDs Max (Tdie)":
                self.idx["ccd"] = i
        self.path = path

    def read(self):
        try:
            files = sorted(self.folder.glob("LibreHardwareMonitorLog-*.csv"), key=lambda p: p.stat().st_mtime)
            if not files:
                return None, None
            if files[-1] != self.path:
                self._open_header(files[-1])
            with self.path.open("rb") as fh:
                fh.seek(0, io.SEEK_END)
                size = fh.tell()
                fh.seek(max(0, size - 8192))
                tail = fh.read().decode("utf-8", errors="replace").splitlines()
            last = next((ln for ln in reversed(tail) if ln and ln[0].isdigit()), None)
            if not last:
                return None, None
            row = last.split(",")
            stamp = datetime.strptime(row[0], "%m/%d/%Y %H:%M:%S")
            if abs((datetime.now() - stamp).total_seconds()) > 5:
                return None, None

            def val(key):
                i = self.idx.get(key)
                try:
                    return float(row[i]) if i is not None and row[i] else None
                except (ValueError, IndexError):
                    return None

            return val("tctl"), val("ccd")
        except OSError:
            return None, None


def make_click_through(win: tk.Tk) -> None:
    GWL_EXSTYLE = -20
    WS_EX_LAYERED, WS_EX_TRANSPARENT = 0x80000, 0x20
    WS_EX_TOOLWINDOW, WS_EX_NOACTIVATE, WS_EX_TOPMOST = 0x80, 0x08000000, 0x8
    hwnd = ctypes.windll.user32.GetParent(win.winfo_id())
    style = ctypes.windll.user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
    ctypes.windll.user32.SetWindowLongW(
        hwnd, GWL_EXSTYLE,
        style | WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE | WS_EX_TOPMOST,
    )


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--log", help="CSV загрузки потоков и температуры")
    ap.add_argument("--interval", type=float, default=0.5)
    ap.add_argument("--cols", type=int, default=8)
    ap.add_argument("--lhm-dir", default=str(LHM_DIR), help="папка с логом LibreHardwareMonitor")
    ap.add_argument("--no-window", action="store_true", help="только лог")
    args = ap.parse_args()

    n = psutil.cpu_count(logical=True) or 1
    cols = args.cols
    rows = (n + cols - 1) // cols
    psutil.cpu_percent(percpu=True)  # первый вызов — точка отсчёта
    lhm = LhmLog(Path(args.lhm_dir))

    writer = fh = None
    if args.log:
        fh = open(args.log, "a", encoding="utf-8", newline="")
        writer = csv.writer(fh)
        if fh.tell() == 0:
            writer.writerow(["WallTime", "Max", "Avg", "Over90", "MaxThread", "Tctl", "CcdMax"]
                            + [f"T{i:02d}" for i in range(n)])
            fh.flush()

    def sample():
        loads = psutil.cpu_percent(percpu=True)
        mx = max(loads)
        tctl, ccd = lhm.read()
        row = {
            "wall": datetime.now().astimezone().isoformat(timespec="milliseconds"),
            "loads": loads, "max": mx, "avg": sum(loads) / len(loads),
            "over90": sum(1 for v in loads if v >= 90), "argmax": loads.index(mx),
            "tctl": tctl, "ccd": ccd,
        }
        if writer:
            fmt = lambda v: "" if v is None else f"{v:.1f}"
            writer.writerow([row["wall"], f"{mx:.1f}", f"{row['avg']:.1f}", row["over90"], row["argmax"],
                             fmt(tctl), fmt(ccd)] + [f"{v:.1f}" for v in loads])
            fh.flush()
        return row

    if args.no_window:
        import time
        while True:
            time.sleep(args.interval)
            sample()

    root = tk.Tk()
    root.overrideredirect(True)
    root.attributes("-topmost", True)
    root.configure(bg=KEY)
    root.wm_attributes("-transparentcolor", KEY)
    root.attributes("-alpha", 0.9)
    width = max(PAD * 2 + cols * (CELL + GAP), 170)
    height = PAD * 2 + rows * (CELL + GAP) + 30
    root.geometry(f"{width}x{height}+{root.winfo_screenwidth() - width - 4}+4")
    cv = tk.Canvas(root, width=width, height=height, bg=KEY, highlightthickness=0)
    cv.pack()
    cells = []
    for i in range(n):
        r, c = divmod(i, cols)
        x, y = PAD + c * (CELL + GAP), PAD + r * (CELL + GAP)
        cells.append(cv.create_rectangle(x, y, x + CELL, y + CELL, fill=color(0), outline="#000000"))
    ty = PAD + rows * (CELL + GAP) + 2

    def label(y):
        # тень чёрным на 1 px, чтобы текст читался без подложки на светлой сцене
        shadow = cv.create_text(PAD + 1, y + 1, anchor="nw", fill="#000000", font=FONT, text="")
        text = cv.create_text(PAD, y, anchor="nw", fill="#f0f2f8", font=FONT, text="")
        return shadow, text

    line1, line2 = label(ty), label(ty + 12)
    root.update_idletasks()
    make_click_through(root)

    def put(pair, text):
        for item in pair:
            cv.itemconfigure(item, text=text)

    def tick():
        row = sample()
        for i, v in enumerate(row["loads"]):
            cv.itemconfigure(cells[i], fill=color(v))
        put(line1, f"поток max {row['max']:.0f}% (#{row['argmax']})  ≥90%: {row['over90']}")
        temp = ""
        if row["tctl"] is not None:
            temp = f"  Tctl {row['tctl']:.0f}°C"
            if row["ccd"] is not None:
                temp += f"  CCD {row['ccd']:.0f}°C"
        put(line2, f"CPU всего {row['avg']:.0f}%{temp}")
        root.attributes("-topmost", True)
        root.after(int(args.interval * 1000), tick)

    root.after(int(args.interval * 1000), tick)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
