# -*- coding: utf-8 -*-
"""Один раз на Framework (CachyOS): MangoHud-конфиг, папка роликов, Proton и параметры запуска плейтеста.

  python3 scripts/linux_setup.py

Proton и параметры запуска Steam хранит в config.vdf и localconfig.vdf и перезаписывает их при выходе,
поэтому эти два пункта меняются только при закрытом Steam (steam -shutdown). Копии — *.bak-sublustrum.
Повторный запуск безопасен: всё перезаписывается теми же значениями.
"""
from __future__ import print_function

import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import linux_steam as st  # noqa: E402

VIDEO = Path.home() / "sublustrum-video"
CONF = Path.home() / ".config" / "MangoHud" / "sublustrum.conf"

# F10 — запись кадров, как PresentMon на Windows. F12 остаётся скриншотом Steam.
MANGOHUD = """\
# Sublustrum, Framework 16. Пишет linux_setup.py — правки здесь перезапишутся.
position=top-left
font_size=18
background_alpha=0.15
gpu_name
vulkan_driver
wine
engine_version
fps
fps_metrics=avg,0.01,0.001
frametime
frame_timing
throttling_status
gpu_stats
gpu_temp
gpu_core_clock
gpu_power
vram
cpu_stats
cpu_temp
cpu_power
cpu_mhz
core_load
core_bars
ram
swap
battery
battery_watt
toggle_logging=F10
toggle_hud=Shift_R+F11
log_interval=0
output_folder={out}
"""


def launch_line():
    return "MANGOHUD_CONFIGFILE={0} mangohud %command%".format(CONF)


def steam_running():
    return subprocess.call(["pgrep", "-x", "steam"], stdout=subprocess.DEVNULL) == 0


def backup(path):
    bak = path.with_name(path.name + ".bak-sublustrum")
    if not bak.exists():
        shutil.copy2(str(path), str(bak))


def set_steam():
    cfg = st.STEAM / "config" / "config.vdf"
    data = st.read_vdf(cfg)
    mapping = st.vdf_path(data, "InstallConfigStore", "Software", "Valve", "Steam", "CompatToolMapping", create=True)
    mapping[st.PLAYTEST] = {"name": st.PROTON, "config": "", "priority": "250"}
    backup(cfg)
    cfg.write_text(st.vdf_dumps(data), encoding="utf-8")

    ud = st.user_dir()
    local = ud / "config" / "localconfig.vdf"
    data = st.read_vdf(local)
    apps = st.vdf_path(data, "UserLocalConfigStore", "Software", "Valve", "Steam", "apps", create=True)
    apps.setdefault(st.PLAYTEST, {})["LaunchOptions"] = launch_line()
    backup(local)
    local.write_text(st.vdf_dumps(data), encoding="utf-8")


def main():
    for tool in ("mangohud", "gpu-screen-recorder", "ffmpeg"):
        print("{0}: {1}".format(tool, shutil.which(tool) or "НЕТ — sudo pacman -S " + tool))
    proton_dir = Path("/usr/share/steam/compatibilitytools.d") / st.PROTON
    print("{0}: {1}".format(st.PROTON, "есть" if proton_dir.is_dir() else "НЕТ — sudo pacman -S proton-cachyos"))

    (VIDEO / "mangohud").mkdir(parents=True, exist_ok=True)
    CONF.parent.mkdir(parents=True, exist_ok=True)
    CONF.write_text(MANGOHUD.format(out=VIDEO / "mangohud"), encoding="utf-8")
    print("MangoHud: " + str(CONF) + ", логи кадров в " + str(VIDEO / "mangohud"))

    if st.compat_tool() == st.PROTON and st.launch_options() == launch_line():
        print("Steam: Proton и параметры запуска уже стоят.")
        return 0
    if steam_running():
        print("Steam запущен — Proton и параметры запуска не тронуты. Закрой его (steam -shutdown) и повтори,")
        print("или выставь руками в свойствах плейтеста:")
        print("  Совместимость → " + st.PROTON)
        print("  Параметры запуска → " + launch_line())
        return 1
    set_steam()
    print("Steam: Proton {0}, параметры запуска: {1}".format(st.compat_tool(), st.launch_options()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
