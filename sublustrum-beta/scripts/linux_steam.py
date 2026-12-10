# -*- coding: utf-8 -*-
"""Steam на Linux: плейтест 4191280, его buildid, Proton, параметры запуска, префикс и папка F12.

  python3 scripts/linux_steam.py      аналог Get-Playtest.ps1: есть ли билд и с чем он запустится

Игру не запускает и ничего не скачивает. Код возврата 3 — плейтеста нет, сессию не начинать.
"""
from __future__ import print_function

import re
import sys
from datetime import datetime
from pathlib import Path

PLAYTEST = "4191280"
STORE = "4151300"
STEAM = Path.home() / ".local" / "share" / "Steam"
PROTON = "proton-cachyos-native"
TOKEN = re.compile(r'"((?:\\.|[^"\\])*)"|([{}])')


# --- VDF: строки остаются как в файле (с экранированием), поэтому запись обратно ничего не портит
def vdf_loads(text):
    stack = [{}]
    key = None
    for m in TOKEN.finditer(text):
        s, brace = m.group(1), m.group(2)
        if brace == "{":
            node = {}
            stack[-1][key] = node
            stack.append(node)
            key = None
        elif brace == "}":
            stack.pop()
        elif key is None:
            key = s
        else:
            stack[-1][key] = s
            key = None
    return stack[0]


def vdf_dumps(node, depth=0):
    out = []
    pad = "\t" * depth
    for k, v in node.items():
        if isinstance(v, dict):
            out.append('{0}"{1}"\n{0}{{\n{2}{0}}}\n'.format(pad, k, vdf_dumps(v, depth + 1)))
        else:
            out.append('{0}"{1}"\t\t"{2}"\n'.format(pad, k, v))
    return "".join(out)


def vdf_path(node, *keys, create=False):
    """Спуск по ключам без учёта регистра (Steam пишет то "Valve", то "valve")."""
    for key in keys:
        found = next((k for k in node if k.lower() == key.lower()), None)
        if found is None:
            if not create:
                return None
            node[key] = {}
            found = key
        node = node[found]
    return node


def read_vdf(path):
    return vdf_loads(Path(path).read_text(encoding="utf-8", errors="replace"))


# --- где что лежит
def libraries():
    paths = [STEAM]
    vdf = STEAM / "steamapps" / "libraryfolders.vdf"
    if vdf.is_file():
        for m in re.finditer(r'"path"\s+"([^"]+)"', vdf.read_text(encoding="utf-8", errors="replace")):
            p = Path(m.group(1))
            if p not in paths:
                paths.append(p)
    return paths


def manifest(app=PLAYTEST):
    for lib in libraries():
        acf = lib / "steamapps" / "appmanifest_{0}.acf".format(app)
        if acf.is_file():
            state = read_vdf(acf).get("AppState", {})
            state["_library"] = str(lib)
            state["_folder"] = str(lib / "steamapps" / "common" / state.get("installdir", ""))
            return state
    return None


def user_dir():
    """Папка userdata последнего вошедшего аккаунта (по свежести localconfig.vdf)."""
    dirs = [d for d in (STEAM / "userdata").glob("[0-9]*") if (d / "config" / "localconfig.vdf").is_file()]
    if not dirs:
        return None
    return max(dirs, key=lambda d: (d / "config" / "localconfig.vdf").stat().st_mtime)


def prefix(app=PLAYTEST):
    for lib in libraries():
        pfx = lib / "steamapps" / "compatdata" / app / "pfx"
        if pfx.is_dir():
            return pfx
    return None


def screenshots_dir(app=PLAYTEST):
    ud = user_dir()
    return ud / "760" / "remote" / app / "screenshots" if ud else None


def compat_tool(app=PLAYTEST):
    cfg = STEAM / "config" / "config.vdf"
    if not cfg.is_file():
        return ""
    mapping = vdf_path(read_vdf(cfg), "InstallConfigStore", "Software", "Valve", "Steam", "CompatToolMapping") or {}
    entry = mapping.get(app) or mapping.get("0") or {}
    return entry.get("name", "") if isinstance(entry, dict) else ""


def launch_options(app=PLAYTEST):
    ud = user_dir()
    if not ud:
        return ""
    apps = vdf_path(read_vdf(ud / "config" / "localconfig.vdf"), "UserLocalConfigStore", "Software", "Valve", "Steam", "apps") or {}
    entry = apps.get(app) or {}
    return entry.get("LaunchOptions", "") if isinstance(entry, dict) else ""


def main():
    print("Steam: " + str(STEAM))
    ok = False
    for app, role in ((PLAYTEST, "плейтест"), (STORE, "страница магазина")):
        m = manifest(app)
        print("")
        if not m:
            print("{0} {1}: манифеста нет".format(role, app))
            continue
        need, got = int(m.get("BytesToDownload") or 0), int(m.get("BytesDownloaded") or 0)
        installed = m.get("buildid", "0") != "0" and not (need and got < need)
        if app == PLAYTEST:
            ok = installed
        print("{0} {1}: {2}".format(role, app, "установлен" if installed else "качается или не докачан"))
        print("  имя: " + m.get("name", ""))
        print("  buildid: " + m.get("buildid", ""))
        if m.get("LastUpdated", "0") != "0":
            print("  обновлён: " + datetime.fromtimestamp(int(m["LastUpdated"])).strftime("%Y-%m-%d %H:%M"))
        print("  папка: " + m["_folder"])
        if need:
            part = Path(m["_library"]) / "steamapps" / "downloading" / app
            if not got and part.is_dir():
                got = sum(f.stat().st_size for f in part.rglob("*") if f.is_file())
            print("  скачано: {0:.1f} из {1:.1f} ГБ".format(got / 1e9, need / 1e9))
    print("")
    print("Proton для {0}: {1}".format(PLAYTEST, compat_tool() or "не выбран (Steam возьмёт свой по умолчанию)"))
    print("Параметры запуска: " + (launch_options() or "пусто (MangoHud не подключён, см. linux_setup.py)"))
    print("Префикс: " + str(prefix() or "ещё не создан (появится после первого запуска)"))
    print("Скриншоты F12: " + str(screenshots_dir() or "нет userdata"))
    if ok:
        print("\nДальше: python3 scripts/linux_session.py start --charter 01-cold-start --build-id " + manifest()["buildid"])
        return 0
    print("\nПлейтест не установлен до конца. Сессию не начинай.")
    return 3


if __name__ == "__main__":
    sys.exit(main())
