"""Снимки сохранений игры во время сессии.

Игра хранит сохранения в AppData\\LocalLow\\Brickworks\\Sublustrum Playtest:
SA.sub — автосохранение, S1.sub, S2.sub… — слоты, *.old — предыдущая версия,
sl_sh_*.bin — миниатюры, meta_file.* — список слотов.

Раз в --interval секунд скрипт сравнивает размер и время изменения этих файлов.
Как только набор изменился и 2 секунды не меняется (игра дописала), весь набор копируется
в sessions/<id>/saves/ЧЧММСС/ и в saves/index.jsonl пишется строка
{"wall": ISO-время, "dir": "ЧЧММСС", "changed": [файлы], "reason": "start"|"change"|"stop"}.
Первый снимок — при запуске (состояние до сессии).

Логи Unity и папку Unity\\ не трогаем. Остановка: Stop-Process; перед этим можно
положить файл saves/STOP — тогда скрипт снимет финальный снимок и выйдет сам.

cut_marks.py берёт для каждой отметки последний снимок до неё (поле save в index.json).
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import time
from datetime import datetime
from pathlib import Path

GAME_DIR = Path(os.environ.get("USERPROFILE", "")) / "AppData/LocalLow/Brickworks/Sublustrum Playtest"
PATTERNS = ("*.sub", "*.old", "*.bin", "meta_file*")


def state(folder: Path) -> dict[str, tuple[int, int]]:
    out = {}
    for pat in PATTERNS:
        for p in folder.glob(pat):
            try:
                st = p.stat()
            except OSError:
                continue
            out[p.name] = (st.st_size, st.st_mtime_ns)
    return out


def snapshot(src: Path, dst_root: Path, names, changed, reason: str) -> None:
    now = datetime.now().astimezone()
    name = now.strftime("%H%M%S")
    dst = dst_root / name
    n = 1
    while dst.exists():
        n += 1
        dst = dst_root / f"{name}-{n}"
    dst.mkdir(parents=True)
    copied = []
    for fn in sorted(names):
        for attempt in range(5):
            try:
                shutil.copy2(src / fn, dst / fn)
                copied.append(fn)
                break
            except OSError:
                time.sleep(0.3)
    with (dst_root / "index.jsonl").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({"wall": now.isoformat(timespec="milliseconds"), "dir": dst.name,
                             "changed": sorted(changed), "files": copied, "reason": reason},
                            ensure_ascii=False) + "\n")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True, help="папка sessions/<id>/saves")
    ap.add_argument("--src", default=str(GAME_DIR))
    ap.add_argument("--interval", type=float, default=1.0)
    ap.add_argument("--settle", type=float, default=2.0, help="сколько секунд набор не должен меняться")
    args = ap.parse_args()
    src, out = Path(args.src), Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    last = state(src)
    snapshot(src, out, last.keys(), [], "start")
    pending, pending_since = None, 0.0
    while True:
        time.sleep(args.interval)
        cur = state(src)
        stop = (out / "STOP").exists()
        if cur != last:
            if cur != pending:
                pending, pending_since = cur, time.monotonic()
            elif time.monotonic() - pending_since >= args.settle or stop:
                changed = [k for k in cur if last.get(k) != cur[k]] + [k for k in last if k not in cur]
                snapshot(src, out, cur.keys(), changed, "change")
                last, pending = cur, None
        if stop:
            snapshot(src, out, cur.keys(), [], "stop")
            (out / "STOP").unlink(missing_ok=True)
            return 0


if __name__ == "__main__":
    raise SystemExit(main())
