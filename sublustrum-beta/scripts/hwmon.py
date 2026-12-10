# -*- coding: utf-8 -*-
"""Сводка выборок macmon. Числа только из выборок, пропуск — если поля не было."""
from __future__ import print_function

import json


# path, подпись, единица, как привести к единице: "num" | "pct" | "gb" | "bps"
METRICS = (
    ("temp.cpu_temp_avg", "Температура CPU", "°C", "num"),
    ("temp.gpu_temp_avg", "Температура GPU", "°C", "num"),
    ("cpu_power", "Мощность CPU", "Вт", "num"),
    ("gpu_power", "Мощность GPU", "Вт", "num"),
    ("ane_power", "Мощность Neural Engine", "Вт", "num"),
    ("ram_power", "Мощность памяти", "Вт", "num"),
    ("display_power", "Мощность экрана", "Вт", "num"),
    ("sys_power", "Мощность системы", "Вт", "num"),
    ("chip_power", "Мощность чипа", "Вт", "num"),
    ("dc_in_power", "Питание от блока", "Вт", "num"),
    ("cpu_usage_pct", "Загрузка CPU", "%", "pct"),
    ("gpu_active_ratio", "Активность GPU", "%", "pct"),
    ("ecpu_freq_mhz", "Частота E-ядер", "МГц", "num"),
    ("pcpu_freq_mhz", "Частота P-ядер", "МГц", "num"),
    ("gpu_freq_mhz", "Частота GPU", "МГц", "num"),
    ("memory.ram_usage", "Занято RAM", "ГБ", "gb"),
    ("memory.swap_usage", "Занято swap", "ГБ", "gb"),
    ("memory.pressure_percent", "Давление памяти", "%", "num"),
    ("gpu_mem_in_use", "Память GPU в работе", "ГБ", "gb"),
    ("gpu_mem_alloc", "Память GPU выделена", "ГБ", "gb"),
    ("battery_percent", "Заряд батареи", "%", "num"),
    ("disk_read", "Чтение диска", "байт/с", "bps"),
    ("disk_write", "Запись диска", "байт/с", "bps"),
    # Linux (linux_sensors.py): на APU мощность — PPT всего чипа, батарея — только при разряде
    ("apu_power", "Мощность APU (PPT)", "Вт", "num"),
    ("battery_drain_w", "Разряд батареи", "Вт", "num"),
    ("cpu_freq_mhz", "Частота CPU, средняя", "МГц", "num"),
    ("cpu_freq_max_mhz", "Частота CPU, макс. ядро", "МГц", "num"),
    ("gpu_mem_gtt", "Память GPU в системной RAM (GTT)", "ГБ", "gb"),
)


def dig(sample, path):
    cur = sample
    for part in path.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return None
        cur = cur[part]
    if isinstance(cur, bool) or cur is None:
        return None
    if isinstance(cur, (int, float)):
        return float(cur)
    return None


def _convert(values, kind, interval_ms):
    seconds = interval_ms / 1000.0 if interval_ms else 1.0
    if seconds <= 0:
        seconds = 1.0
    out = []
    for value in values:
        if kind == "pct":
            out.append(value * 100.0 if value <= 1.5 else value)
        elif kind == "gb":
            out.append(value / float(1024 ** 3))
        elif kind == "bps":
            out.append(value / seconds)
        else:
            out.append(value)
    return out


def _stats(values):
    return {
        "min": min(values),
        "avg": sum(values) / float(len(values)),
        "max": max(values),
    }


def summarize(samples, interval_ms):
    """samples — список объектов macmon pipe. Пустые и битые пропускаются."""
    rows = [sample for sample in samples if isinstance(sample, dict)]
    metrics = []
    missing = []
    for path, label, unit, kind in METRICS:
        raw = []
        for sample in rows:
            value = dig(sample, path)
            if value is not None:
                raw.append(value)
        if not raw:
            missing.append(path)
            continue
        stat = _stats(_convert(raw, kind, interval_ms))
        stat.update({"id": path, "label": label, "unit": unit})
        metrics.append(stat)

    fans = {}
    charging = None
    plugged = None
    for sample in rows:
        for fan in sample.get("fans") or []:
            if not isinstance(fan, dict):
                continue
            name = str(fan.get("name") or "fan")
            rpm = fan.get("rpm")
            slot = fans.setdefault(name, {"name": name, "rpms": [], "rpm_limit": fan.get("max_rpm")})
            if isinstance(rpm, (int, float)) and not isinstance(rpm, bool):
                slot["rpms"].append(float(rpm))
            if fan.get("max_rpm") is not None:
                slot["rpm_limit"] = fan.get("max_rpm")
        if "battery_charging" in sample:
            charging = bool(sample.get("battery_charging"))
        if "battery_plugged" in sample:
            plugged = bool(sample.get("battery_plugged"))

    fan_rows = []
    for name in sorted(fans):
        slot = fans[name]
        rpms = slot["rpms"]
        fan_rows.append({
            "name": name,
            "rpm_min": min(rpms) if rpms else None,
            "rpm_avg": (sum(rpms) / float(len(rpms))) if rpms else None,
            "rpm_max": max(rpms) if rpms else None,
            "rpm_limit": slot.get("rpm_limit"),
        })

    return {
        "tool": "macmon",
        "interval_ms": interval_ms,
        "samples": len(rows),
        "metrics": metrics,
        "fans": fan_rows,
        "battery_charging_last": charging,
        "battery_plugged_last": plugged,
        "missing": missing,
    }


def load_jsonl(path):
    rows = []
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except ValueError:
                continue
    return rows
