"""Метрики процесса игры во время сессии: потоки, память, диск, видеопамять, фоновые процессы.

  pythonw scripts/proc_mon.py --out sessions/<id>/video [--exe Sublustrum.exe] [--interval 0.5]

Ждёт процесс игры, потом раз в --interval секунд пишет (каждая строка сразу на диск):

  proc.csv     WallTime, Pid, CpuPct (в долях одного ядра, 100 = одно ядро), Threads, Handles,
               PrivateMB, WorkingSetMB, PageFaults (за интервал), ReadMBs, WriteMBs, ReadOps, WriteOps,
               VramDedicatedMB, VramSharedMB (процесс игры), AdapterDedicatedMB, AdapterSharedMB (вся видеокарта)
  threads.csv  WallTime, Tid, Name, CpuPct, Main — 8 самых загруженных потоков игры за интервал.
               Name — имя потока (GetThreadDescription; Unity называет свои потоки), Main=1 — самый ранний
               поток процесса (главный поток Unity).
  bg.csv       раз в 5 с: WallTime, Name, Pid, CpuPct — процессы кроме игры с загрузкой выше 1 % одного ядра.

Видеопамять — счётчики Windows «GPU Process Memory» и «GPU Adapter Memory» (PDH). Рост Shared у игры
при Dedicated около предела — ресурсы не помещаются в видеопамять и уходят в системную.

Если игра закрылась — ждёт следующий запуск (новый Pid в строках). Остановка: Stop-Process.
"""
from __future__ import annotations

import argparse
import csv
import ctypes
import time
from ctypes import wintypes
from datetime import datetime
from pathlib import Path

import psutil

k32 = ctypes.WinDLL("kernel32", use_last_error=True)
pdh = ctypes.WinDLL("pdh")
THREAD_QUERY_LIMITED_INFORMATION = 0x0800
PDH_FMT_DOUBLE = 0x00000200
PDH_MORE_DATA = 0x800007D2

k32.OpenThread.restype = wintypes.HANDLE
k32.OpenThread.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
k32.CloseHandle.argtypes = [wintypes.HANDLE]
k32.LocalFree.argtypes = [ctypes.c_void_p]
try:
    GetThreadDescription = k32.GetThreadDescription
    GetThreadDescription.argtypes = [wintypes.HANDLE, ctypes.POINTER(ctypes.c_wchar_p)]
    GetThreadDescription.restype = ctypes.c_long
except AttributeError:  # до Windows 10 1607
    GetThreadDescription = None
k32.GetThreadTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4


def thread_info(tid: int):
    """(имя, время создания) потока или (None, None)."""
    h = k32.OpenThread(THREAD_QUERY_LIMITED_INFORMATION, False, tid)
    if not h:
        return None, None
    try:
        name = None
        if GetThreadDescription:
            p = ctypes.c_wchar_p()
            if GetThreadDescription(h, ctypes.byref(p)) >= 0 and p.value:
                name = p.value
                k32.LocalFree(p)
        c, e, kk, u = (wintypes.FILETIME() for _ in range(4))
        created = None
        if k32.GetThreadTimes(h, ctypes.byref(c), ctypes.byref(e), ctypes.byref(kk), ctypes.byref(u)):
            created = (c.dwHighDateTime << 32) | c.dwLowDateTime
        return name, created
    finally:
        k32.CloseHandle(h)


class PDH_FMT_COUNTERVALUE(ctypes.Structure):
    _fields_ = [("CStatus", wintypes.DWORD), ("doubleValue", ctypes.c_double)]


class PDH_ITEM(ctypes.Structure):
    _fields_ = [("szName", ctypes.c_wchar_p), ("FmtValue", PDH_FMT_COUNTERVALUE)]


class Pdh:
    """Счётчики с подстановкой (*) — значения по экземплярам."""

    def __init__(self, paths):
        self.q = wintypes.HANDLE()
        self.ok = pdh.PdhOpenQueryW(None, None, ctypes.byref(self.q)) == 0
        self.c = {}
        for key, path in paths.items():
            h = wintypes.HANDLE()
            if self.ok and pdh.PdhAddEnglishCounterW(self.q, path, None, ctypes.byref(h)) == 0:
                self.c[key] = h
        if self.c:
            pdh.PdhCollectQueryData(self.q)

    def read(self):
        out = {k: {} for k in self.c}
        if not self.c or pdh.PdhCollectQueryData(self.q) != 0:
            return out
        for key, h in self.c.items():
            size, count = wintypes.DWORD(0), wintypes.DWORD(0)
            r = pdh.PdhGetFormattedCounterArrayW(h, PDH_FMT_DOUBLE, ctypes.byref(size), ctypes.byref(count), None)
            if (r & 0xFFFFFFFF) != PDH_MORE_DATA:
                continue
            buf = (ctypes.c_byte * size.value)()
            if pdh.PdhGetFormattedCounterArrayW(h, PDH_FMT_DOUBLE, ctypes.byref(size), ctypes.byref(count), buf) != 0:
                continue
            items = ctypes.cast(buf, ctypes.POINTER(PDH_ITEM))
            for i in range(count.value):
                out[key][items[i].szName] = items[i].FmtValue.doubleValue
        return out


def opener(path: Path, header):
    new = not path.exists() or path.stat().st_size == 0
    fh = path.open("a", encoding="utf-8", newline="")
    w = csv.writer(fh)
    if new:
        w.writerow(header)
        fh.flush()
    return fh, w


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True, help="папка sessions/<id>/video")
    ap.add_argument("--exe", default="Sublustrum.exe")
    ap.add_argument("--interval", type=float, default=0.5)
    ap.add_argument("--top", type=int, default=8)
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    pf, pw = opener(out / "proc.csv", ["WallTime", "Pid", "CpuPct", "Threads", "Handles", "PrivateMB", "WorkingSetMB",
                                       "PageFaults", "ReadMBs", "WriteMBs", "ReadOps", "WriteOps",
                                       "VramDedicatedMB", "VramSharedMB", "AdapterDedicatedMB", "AdapterSharedMB"])
    tf, tw = opener(out / "threads.csv", ["WallTime", "Tid", "Name", "CpuPct", "Main"])
    bf, bw = opener(out / "bg.csv", ["WallTime", "Name", "Pid", "CpuPct"])
    gpu = Pdh({"pd": r"\GPU Process Memory(*)\Dedicated Usage", "ps": r"\GPU Process Memory(*)\Shared Usage",
               "ad": r"\GPU Adapter Memory(*)\Dedicated Usage", "as": r"\GPU Adapter Memory(*)\Shared Usage"})
    MB = 1024 * 1024

    while True:
        proc = next((p for p in psutil.process_iter(["name"]) if (p.info["name"] or "").lower() == args.exe.lower()), None)
        if proc is None:
            time.sleep(1.0)
            continue
        pid = proc.pid
        names, created = {}, {}
        prev_t = prev_threads = prev_io = prev_mem = None
        last_bg = 0.0
        for p in psutil.process_iter():
            try:
                p.cpu_percent(None)
            except psutil.Error:
                pass
        try:
            while True:
                t = time.perf_counter()
                wall = datetime.now().astimezone().isoformat(timespec="milliseconds")
                with proc.oneshot():
                    ths = {x.id: x.user_time + x.system_time for x in proc.threads()}
                    io = proc.io_counters()
                    mem = proc.memory_info()
                    handles = proc.num_handles()
                    cpu_total = proc.cpu_percent(None)
                for tid in ths:
                    if tid not in created or (names.get(tid) is None and int(t) % 10 == 0):
                        names[tid], created[tid] = thread_info(tid)
                main_tid = min((c, tid) for tid, c in created.items() if tid in ths and c)[1] if any(
                    created.get(tid) for tid in ths) else None
                g = gpu.read()

                def vram(key, adapter=False):
                    vals = g.get(key, {})
                    if adapter:
                        return sum(vals.values()) / MB if vals else None
                    s = [v for n, v in vals.items() if n.startswith(f"pid_{pid}_")]
                    return sum(s) / MB if s else None

                if prev_t is not None:
                    dt = t - prev_t
                    faults = mem.num_page_faults - prev_mem.num_page_faults
                    fmt = lambda v: "" if v is None else f"{v:.1f}"
                    pw.writerow([wall, pid, f"{cpu_total:.1f}", len(ths), handles, f"{mem.private / MB:.1f}",
                                 f"{mem.rss / MB:.1f}", faults,
                                 f"{(io.read_bytes - prev_io.read_bytes) / MB / dt:.2f}",
                                 f"{(io.write_bytes - prev_io.write_bytes) / MB / dt:.2f}",
                                 io.read_count - prev_io.read_count, io.write_count - prev_io.write_count,
                                 fmt(vram("pd")), fmt(vram("ps")), fmt(vram("ad", True)), fmt(vram("as", True))])
                    pf.flush()
                    load = sorted(((ths[tid] - prev_threads.get(tid, ths[tid])) / dt * 100, tid) for tid in ths)
                    for v, tid in reversed(load[-args.top:]):
                        tw.writerow([wall, tid, names.get(tid) or "", f"{v:.1f}", int(tid == main_tid)])
                    tf.flush()
                    if t - last_bg >= 5.0:
                        last_bg = t
                        for p in psutil.process_iter(["name"]):
                            if p.pid in (pid, 0):
                                continue
                            try:
                                v = p.cpu_percent(None)
                            except psutil.Error:
                                continue
                            if v > 1.0:
                                bw.writerow([wall, p.info["name"], p.pid, f"{v:.1f}"])
                        bf.flush()
                prev_t, prev_threads, prev_io, prev_mem = t, ths, io, mem
                time.sleep(max(0.0, args.interval - (time.perf_counter() - t)))
        except psutil.NoSuchProcess:
            continue


if __name__ == "__main__":
    raise SystemExit(main())
