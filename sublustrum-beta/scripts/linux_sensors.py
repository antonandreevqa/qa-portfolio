# -*- coding: utf-8 -*-
"""Датчики Framework 16 на Linux (CachyOS) из sysfs и /proc, без root.

Выборка — json-строка в hw.jsonl с теми же ключами, что у macmon, где смысл совпадает,
поэтому сводку считает hwmon.summarize, а таблицу рисует build_report.py.
Свои ключи (apu_power, battery_drain_w, cpu_freq_*, gpu_mem_gtt) добавлены в hwmon.METRICS.

  python3 scripts/linux_sensors.py            одна выборка на экран (проверка)
  python3 scripts/linux_sensors.py --out F    писать в F раз в --interval-ms до SIGTERM
"""
from __future__ import print_function

import argparse
import json
import signal
import sys
import time
from pathlib import Path

HWMON = Path("/sys/class/hwmon")


def read(path, cast=float):
    try:
        return cast(Path(path).read_text().strip())
    except (OSError, ValueError):
        return None


def hwmon_by_name():
    found = {}
    for node in sorted(HWMON.glob("hwmon*")):
        name = read(node / "name", str)
        if name and name not in found:
            found[name] = node
    return found


def labelled(node, prefix, label):
    for path in node.glob(prefix + "*_label"):
        if read(path, str) == label:
            return read(str(path).replace("_label", "_input"))
    return None


def drm_device():
    for card in sorted(Path("/sys/class/drm").glob("card[0-9]")):
        dev = card / "device"
        if (dev / "gpu_busy_percent").exists():
            return dev
    return None


def sclk_mhz(dev):
    try:
        for line in (dev / "pp_dpm_sclk").read_text().splitlines():
            if line.strip().endswith("*"):
                return float(line.split(":")[1].strip().rstrip("*").strip().lower().replace("mhz", ""))
    except (OSError, ValueError, IndexError):
        pass
    return None


class CpuTimes(object):
    def __init__(self):
        self.prev = self._read()

    @staticmethod
    def _read():
        try:
            parts = Path("/proc/stat").read_text().splitlines()[0].split()[1:]
            values = [int(x) for x in parts]
        except (OSError, ValueError, IndexError):
            return None
        idle = values[3] + (values[4] if len(values) > 4 else 0)
        return idle, sum(values)

    def ratio(self):
        cur = self._read()
        if not cur or not self.prev:
            self.prev = cur
            return None
        d_idle, d_total = cur[0] - self.prev[0], cur[1] - self.prev[1]
        self.prev = cur
        if d_total <= 0:
            return None
        return max(0.0, 1.0 - d_idle / float(d_total))


class DiskBytes(object):
    """Сумма по nvme-дискам (не разделам), байты с прошлой выборки."""

    def __init__(self):
        self.prev = self._read()

    @staticmethod
    def _read():
        read_b = write_b = 0
        try:
            for line in Path("/proc/diskstats").read_text().splitlines():
                f = line.split()
                if len(f) > 9 and f[2].startswith("nvme") and "p" not in f[2][4:]:
                    read_b += int(f[5]) * 512
                    write_b += int(f[9]) * 512
        except (OSError, ValueError):
            return None
        return read_b, write_b

    def delta(self):
        cur = self._read()
        prev, self.prev = self.prev, cur
        if not cur or not prev:
            return None, None
        return cur[0] - prev[0], cur[1] - prev[1]


def meminfo():
    out = {}
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            key, rest = line.split(":", 1)
            out[key] = int(rest.split()[0]) * 1024
    except (OSError, ValueError):
        pass
    return out


def cpu_freqs():
    values = []
    for path in Path("/sys/devices/system/cpu").glob("cpu[0-9]*/cpufreq/scaling_cur_freq"):
        v = read(path)
        if v:
            values.append(v / 1000.0)
    return values


def sample(nodes, dev, cpu, disk):
    s = {"t": time.time(), "temp": {}}
    k10 = nodes.get("k10temp")
    if k10:
        tctl = labelled(k10, "temp", "Tctl")
        if tctl is not None:
            s["temp"]["cpu_temp_avg"] = tctl / 1000.0
    gpu = nodes.get("amdgpu")
    if gpu:
        edge = labelled(gpu, "temp", "edge")
        if edge is not None:
            s["temp"]["gpu_temp_avg"] = edge / 1000.0
        # на APU это PPT всего чипа (CPU + GPU), в микроваттах
        ppt = read(gpu / "power1_input") or read(gpu / "power1_average")
        if ppt is not None:
            s["apu_power"] = ppt / 1e6
    if dev:
        busy = read(dev / "gpu_busy_percent")
        if busy is not None:
            s["gpu_active_ratio"] = busy / 100.0
        mhz = sclk_mhz(dev)
        if mhz is not None:
            s["gpu_freq_mhz"] = mhz
        vram = read(dev / "mem_info_vram_used")
        gtt = read(dev / "mem_info_gtt_used")
        if vram is not None:
            s["gpu_mem_in_use"] = vram
        if gtt is not None:
            s["gpu_mem_gtt"] = gtt
    ratio = cpu.ratio()
    if ratio is not None:
        s["cpu_usage_pct"] = ratio
    freqs = cpu_freqs()
    if freqs:
        s["cpu_freq_mhz"] = sum(freqs) / len(freqs)
        s["cpu_freq_max_mhz"] = max(freqs)
    mem = meminfo()
    if "MemTotal" in mem and "MemAvailable" in mem:
        s["memory"] = {"ram_usage": mem["MemTotal"] - mem["MemAvailable"]}
        if "SwapTotal" in mem and "SwapFree" in mem:
            s["memory"]["swap_usage"] = mem["SwapTotal"] - mem["SwapFree"]
    rd, wr = disk.delta()
    if rd is not None:
        s["disk_read"], s["disk_write"] = rd, wr
    bat = Path("/sys/class/power_supply/BAT1")
    cap = read(bat / "capacity")
    if cap is not None:
        s["battery_percent"] = cap
    status = read(bat / "status", str)
    ac = read("/sys/class/power_supply/ACAD/online", int)
    if ac is not None:
        s["battery_plugged"] = bool(ac)
    if status:
        s["battery_charging"] = status == "Charging"
        if status == "Discharging":
            cur, volt = read(bat / "current_now"), read(bat / "voltage_now")
            if cur and volt:
                s["battery_drain_w"] = cur * volt / 1e12
    ec = nodes.get("cros_ec")
    if ec:
        s["fans"] = []
        for path in sorted(ec.glob("fan*_input")):
            rpm = read(path)
            if rpm is not None:
                s["fans"].append({"name": path.name.split("_")[0], "rpm": rpm})
    return s


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", default="")
    ap.add_argument("--interval-ms", type=int, default=1000)
    args = ap.parse_args(argv)
    nodes, dev = hwmon_by_name(), drm_device()
    cpu, disk = CpuTimes(), DiskBytes()
    if not args.out:
        time.sleep(1.0)
        print(json.dumps(sample(nodes, dev, cpu, disk), ensure_ascii=False, indent=2))
        return 0
    stop = []
    signal.signal(signal.SIGTERM, lambda *_: stop.append(1))
    signal.signal(signal.SIGINT, lambda *_: stop.append(1))
    period = args.interval_ms / 1000.0
    with open(args.out, "a", encoding="utf-8") as fh:
        while not stop:
            time.sleep(period)
            fh.write(json.dumps(sample(nodes, dev, cpu, disk)) + "\n")
            fh.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
