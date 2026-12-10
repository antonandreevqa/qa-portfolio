"""Время у строк Player.log: Unity своё время в лог не пишет.

  pythonw scripts/log_tail.py --out sessions/<id>/video/logtimes.csv

Раз в 100 мс смотрит, сколько строк дописалось в Player.log, и пишет строку
WallTime, Gen, LineFrom, LineTo, Bytes, Sound, Exceptions:
  Gen        — номер файла: игра при запуске переименовывает Player.log в Player-prev.log и начинает новый;
  LineFrom..LineTo — номера строк (с 1) этого файла, появившихся к WallTime;
  Sound      — сколько из них про звук («Player sound» / «STOP Player sound»);
  Exceptions — сколько строк с «Exception».
Текста строк в файле нет: в сыром логе есть путь с именем пользователя. Номера строк совпадают
с logs/redacted (redact_log.py правит строки, но не удаляет и не склеивает их).
Остановка: Stop-Process.
"""
from __future__ import annotations

import argparse
import csv
import os
import time
from datetime import datetime
from pathlib import Path

DEFAULT = Path(os.environ.get("USERPROFILE", "")) / "AppData/LocalLow/Brickworks/Sublustrum Playtest/Player.log"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--log", default=str(DEFAULT))
    ap.add_argument("--interval", type=float, default=0.1)
    args = ap.parse_args()
    log, out = Path(args.log), Path(args.out)
    new = not out.exists() or out.stat().st_size == 0
    fh = out.open("a", encoding="utf-8", newline="")
    w = csv.writer(fh)
    if new:
        w.writerow(["WallTime", "Gen", "LineFrom", "LineTo", "Bytes", "Sound", "Exceptions"])
        fh.flush()

    gen, pos, line, ident, tail = 0, 0, 0, None, b""
    while True:
        time.sleep(args.interval)
        try:
            st = log.stat()
        except OSError:
            continue
        cur = (st.st_ctime_ns,)
        if ident is None or cur != ident or st.st_size < pos:
            # новый файл (новый запуск игры) или обрезан
            gen, pos, line, tail, ident = gen + 1, 0, 0, b"", cur
        if st.st_size == pos:
            continue
        try:
            with log.open("rb") as f:
                f.seek(pos)
                data = f.read(st.st_size - pos)
        except OSError:
            continue
        pos += len(data)
        chunk = tail + data
        lines = chunk.split(b"\n")
        tail = lines.pop()  # недописанная строка
        if not lines:
            continue
        wall = datetime.now().astimezone().isoformat(timespec="milliseconds")
        sound = sum(1 for l in lines if b"Player sound" in l)
        exc = sum(1 for l in lines if b"Exception" in l)
        w.writerow([wall, gen, line + 1, line + len(lines), len(data), sound, exc])
        fh.flush()
        line += len(lines)


if __name__ == "__main__":
    raise SystemExit(main())
