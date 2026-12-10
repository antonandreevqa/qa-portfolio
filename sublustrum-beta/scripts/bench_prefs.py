"""Настройки графики Sublustrum через реестр (PlayerPrefs) для вариантов замера.

  py -3 scripts/bench_prefs.py show
  py -3 scripts/bench_prefs.py backup <файл.json>
  py -3 scripts/bench_prefs.py set shadow_quality=1 soft_shadows=0
  py -3 scripts/bench_prefs.py variant <варианты.json> <имя>      — применить вариант (от базового)
  py -3 scripts/bench_prefs.py restore <файл.json>

Игра хранит настройки в HKCU\\Software\\Brickworks\\Sublustrum Playtest как <имя>_h<хеш> (DWORD).
Unity перезаписывает их при выходе, поэтому менять только при закрытой игре — скрипт это проверяет.
Варианты — scripts/bench_variants.json: "base" — полный набор, остальные — отличия от него.
"""
from __future__ import annotations

import json
import re
import sys
import winreg
from pathlib import Path

import psutil

KEY = r"Software\Brickworks\Sublustrum Playtest"
SKIP = re.compile(r"^(unity|Unity)|installation|session|consent|analytics|platform_|cloud")


def names():
    out = {}
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY) as k:
        i = 0
        while True:
            try:
                raw, val, typ = winreg.EnumValue(k, i)
            except OSError:
                break
            i += 1
            out[re.sub(r"_h\d+$", "", raw)] = (raw, val, typ)
    return out


def current():
    return {n: v for n, (raw, v, t) in names().items() if t == winreg.REG_DWORD and not SKIP.search(n)}


def game_running():
    return any((p.info["name"] or "").lower() == "sublustrum.exe" for p in psutil.process_iter(["name"]))


def apply(values: dict):
    if game_running():
        sys.exit("игра запущена: Unity перезапишет настройки при выходе. Закрой игру и повтори.")
    have = names()
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY, 0, winreg.KEY_SET_VALUE) as k:
        for n, v in values.items():
            if n not in have:
                sys.exit(f"нет настройки {n} (её ещё ни разу не меняли в меню?)")
            winreg.SetValueEx(k, have[n][0], 0, winreg.REG_DWORD, int(v))
    print(json.dumps(values, ensure_ascii=False))


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    cmd, rest = sys.argv[1], sys.argv[2:]
    if cmd == "show":
        print(json.dumps(current(), ensure_ascii=False, indent=1))
    elif cmd == "backup":
        Path(rest[0]).write_text(json.dumps(current(), ensure_ascii=False, indent=1), encoding="utf-8")
        print(rest[0])
    elif cmd == "restore":
        apply(json.loads(Path(rest[0]).read_text(encoding="utf-8")))
    elif cmd == "set":
        apply({a.split("=")[0]: int(a.split("=")[1]) for a in rest})
    elif cmd == "variant":
        v = json.loads(Path(rest[0]).read_text(encoding="utf-8"))
        vals = dict(v["base"])
        vals.update(v["variants"][rest[1]].get("prefs", {}))
        apply(vals)
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
