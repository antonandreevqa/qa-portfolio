"""Запись системного звука (WASAPI loopback выхода по умолчанию), не микрофона.

Пишет сырой PCM s16le в --out (например audio.pcm) и рядом audio.json:
{"device", "rate", "channels", "format": "s16le", "started_at": ISO-время первого сэмпла}.
Сырой поток, а не WAV: процесс останавливают Stop-Process, заголовок WAV тогда остался бы битым.

Loopback не отдаёт данных, пока в системе ничего не играет. Тогда скрипт дописывает тишину
по часам, чтобы секунда файла совпадала с секундой стены (started_at + позиция/rate).

Склейка с роликом — в cut_marks.py (по времени стены).
"""
from __future__ import annotations

import argparse
import json
import time
from datetime import datetime, timedelta
from pathlib import Path

import pyaudiowpatch as pyaudio


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True, help="путь к audio.pcm")
    ap.add_argument("--seconds", type=float, default=0, help="для проверки: сколько писать, 0 — до остановки")
    args = ap.parse_args()

    pa = pyaudio.PyAudio()
    wasapi = pa.get_host_api_info_by_type(pyaudio.paWASAPI)
    out_dev = pa.get_device_info_by_index(wasapi["defaultOutputDevice"])
    loop = next((d for d in pa.get_loopback_device_info_generator() if out_dev["name"] in d["name"]), None)
    if loop is None:
        print(f"нет loopback для {out_dev['name']}")
        return 2
    rate, ch = int(loop["defaultSampleRate"]), int(loop["maxInputChannels"])
    frame_bytes = 2 * ch
    chunk = rate // 50  # 20 мс

    stream = pa.open(format=pyaudio.paInt16, channels=ch, rate=rate, input=True,
                     input_device_index=loop["index"], frames_per_buffer=chunk)
    t0 = time.perf_counter()
    started = datetime.now().astimezone()
    meta = {"device": loop["name"], "rate": rate, "channels": ch, "format": "s16le",
            "started_at": started.isoformat(timespec="milliseconds")}
    out = Path(args.out)
    out.with_name("audio.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    written = 0
    with out.open("wb") as fh:
        while True:
            elapsed = time.perf_counter() - t0
            if args.seconds and elapsed >= args.seconds:
                break
            avail = stream.get_read_available()
            if avail >= chunk:
                data = stream.read(avail, exception_on_overflow=False)
                fh.write(data)
                written += len(data) // frame_bytes
            else:
                lag = int(elapsed * rate) - written
                if lag > rate // 5:  # дольше 200 мс нет данных — тишина
                    pad = lag - chunk
                    fh.write(b"\x00" * pad * frame_bytes)
                    written += pad
                time.sleep(0.01)
            fh.flush()
    stream.close()
    pa.terminate()
    print(f"{written / rate:.1f} с, {meta['device']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
